"""Turn a voice note into text, so speech reaches the *same* capture path
typed messages do.

⚠️ This closes a gap, not a new feature. Ticket 04 settled it explicitly --
*"Voice needs no new design. `transcribe.py` feeds the same capture path,
so spoken amounts ('spent twelve dollars on lunch') reach the same
extractor as typed ones"* -- and listed the predecessor's `transcribe.py`
as **port as-is**. It was never ported, and voice instead fell into
07 D4's media-to-Motivation-clip branch, which sits ahead of every other
route in `bot.py`. The result: a spoken Completion was silently filed as a
motivational clip and answered with a receipt claiming exactly that. The
single-capture-flow property 04 was protecting -- "the two input adapters
could never drift" -- only holds if this module exists.

Telegram voice notes are OGG/Opus, which OpenRouter's `input_audio`
content part accepts directly, so there is no transcoding step and no
`ffmpeg` dependency. Ported from the predecessor's version but rewritten
onto `httpx` and the repo's own env-var conventions rather than the
`openai` SDK plus `tenacity`, since this project keeps its dependency list
minimal and already speaks to OpenRouter over `httpx` in
`telegram_client.call_openrouter`.

⚠️ A separate model from the text classifier: `OPENROUTER_MODEL`'s
mid-tier default does not accept audio at all. `OPENROUTER_VOICE_MODEL`
is therefore its own setting, and audio tokens price higher than text --
budget accordingly (04 D9's ~$0.25-1/month covers classification only).
"""
from __future__ import annotations

import base64
import os
from collections.abc import Callable
from typing import Any

import httpx

OPENROUTER_API_KEY_ENV_VAR = "OPENROUTER_API_KEY"
OPENROUTER_VOICE_MODEL_ENV_VAR = "OPENROUTER_VOICE_MODEL"
DEFAULT_VOICE_MODEL = "google/gemini-2.5-flash"

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

_INSTRUCTION = (
    "Transcribe this voice note verbatim. Reply with ONLY the transcription -- "
    "no commentary, no quotes, no markdown."
)


class TranscriptionError(RuntimeError):
    """Audio could not be turned into usable text.

    Raised rather than returning an empty string so the caller must decide
    what the user sees. `bot.py` turns this into a plain "couldn't make out
    that voice note" reply -- never a silent drop, and never a receipt
    claiming something was recorded when nothing was."""


# Injectable purely so tests can exercise the real call-shaping and the
# real error paths without a network -- mirrors `bot_ops.classifier`'s own
# `ModelCaller` seam, which is why `bot_ops/` still contains no live
# network code of its own.
AudioCaller = Callable[[list[dict[str, Any]]], str]


def _call_openrouter_audio(messages: list[dict[str, Any]]) -> str:
    api_key = os.environ.get(OPENROUTER_API_KEY_ENV_VAR)
    if not api_key:
        raise RuntimeError(f"required environment variable {OPENROUTER_API_KEY_ENV_VAR} is not set")
    model = os.environ.get(OPENROUTER_VOICE_MODEL_ENV_VAR, DEFAULT_VOICE_MODEL)

    with httpx.Client() as client:
        response = client.post(
            OPENROUTER_URL,
            headers={"Authorization": f"Bearer {api_key}"},
            json={"model": model, "messages": messages, "temperature": 0},
            timeout=60.0,
        )
        response.raise_for_status()
        return str(response.json()["choices"][0]["message"]["content"] or "")


def transcribe(
    audio_bytes: bytes,
    *,
    audio_format: str = "ogg",
    call_audio_model: AudioCaller = _call_openrouter_audio,
) -> str:
    """Voice-note bytes in, verbatim text out.

    The text is returned raw, exactly as spoken, and handed unchanged to
    `bot_ops.dispatch.handle_inbound_text` -- deliberately no cleanup,
    keyword-stripping or pre-parsing here. Anything this module "helpfully"
    normalised would be a second, divergent interpretation of a capture,
    which is the precise drift 04 called out.
    """
    if not audio_bytes:
        raise TranscriptionError("empty audio")

    messages: list[dict[str, Any]] = [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": _INSTRUCTION},
                {
                    "type": "input_audio",
                    "input_audio": {
                        "data": base64.b64encode(audio_bytes).decode(),
                        "format": audio_format,
                    },
                },
            ],
        }
    ]

    text = call_audio_model(messages).strip()
    if not text:
        raise TranscriptionError("model returned an empty transcription")
    return text
