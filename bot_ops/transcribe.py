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
minimal.

The real model call is `clients.openrouter.call_openrouter_audio`, passed
in by `bot_transport.messages` as `call_audio_model`. It used to be this
function's default argument, which put live network code in `bot_ops`
(ticket 126, item 3). The voice model is its own setting,
`OPENROUTER_VOICE_MODEL`, documented there.
"""
from __future__ import annotations

import base64
from collections.abc import Callable
from typing import Any

_INSTRUCTION = (
    "Transcribe this voice note verbatim. Reply with ONLY the transcription -- "
    "no commentary, no quotes, no markdown."
)


class TranscriptionError(RuntimeError):
    """Audio could not be turned into usable text.

    Raised rather than returning an empty string so the caller must decide
    what the user sees. `bot_transport.messages` turns this into a plain "couldn't make out
    that voice note" reply -- never a silent drop, and never a receipt
    claiming something was recorded when nothing was."""


# Injected, never defaulted -- mirrors `bot_ops.classifier`'s own
# `ModelCaller` seam, which is why `bot_ops/` contains no live network code
# of its own. The real one is `clients.openrouter.call_openrouter_audio`.
AudioCaller = Callable[[list[dict[str, Any]]], str]


def transcribe(
    audio_bytes: bytes,
    *,
    audio_format: str = "ogg",
    call_audio_model: AudioCaller,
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
