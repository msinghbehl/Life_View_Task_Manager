"""Every OpenRouter call this system makes.

`make_model_caller` builds the text callers: the classifier's (JSON),
coaching prose, and the optional nutrition upgrade
(`make_food_model_caller`). `call_openrouter_audio` transcribes a voice
note. All of it runs over raw `httpx`. The project keeps one HTTP library
and no SDKs ("keep dependencies minimal").
"""
from __future__ import annotations

import os
from typing import Any

import httpx

from core.model_caller import ModelCaller

OPENROUTER_API_KEY_ENV_VAR = "OPENROUTER_API_KEY"
OPENROUTER_MODEL_ENV_VAR = "OPENROUTER_MODEL"
# ⚠️ An OPTIONAL stronger model for nutrition estimation only.
#
# The classifier runs on every single message and is the entire per-message
# cost (04 D9, ~$0.25-1/month at the mid-tier default). Upgrading *it*
# multiplies the main cost driver, and the bugs found there have been
# prompt bugs, not capability ones -- a compound dish name split into its
# fillings was fixed by describing the distinction, not by a bigger model.
#
# The nutrition lookup is different on both axes: it fires only for a food
# not already in the table (rare, and rarer over time as the table fills),
# and it is the one call where reasoning quality maps straight onto number
# accuracy -- decomposing "half a plate of chicken rice dish" into
# rice, chicken and sauce is exactly the kind of work a stronger model
# does better. Narrow scope, real payoff.
#
# Unset, it falls back to the ordinary model, so nothing changes for
# anyone who does not set it.
OPENROUTER_FOOD_MODEL_ENV_VAR = "OPENROUTER_FOOD_MODEL"
OPENROUTER_FALLBACKS_ENV_VAR = "OPENROUTER_FALLBACKS"
DEFAULT_OPENROUTER_MODEL = "anthropic/claude-haiku-4.5"  # mid-tier, per 04 D9

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


def _strip_json_fence(text: str) -> str:
    """Unwrap a Markdown code fence around a JSON reply, if present.

    ⚠️ **This is what made the bot work at all.** `response_format:
    json_object` is an OpenAI-family parameter; Anthropic models reached
    through OpenRouter ignore it and answer in prose habits -- wrapping
    the object in ```json ... ```. The HTTP call still returns 200 with a
    perfectly good body, so nothing raised and no fallback model was ever
    tried; `json.loads` then failed on the backticks and **every single
    message became `Unclassified`**. A 100% capture failure that looked,
    from the outside, like a model that could not understand plain
    English.

    Stripping here rather than in `bot_ops.classifier_parse` is
    deliberate: this is a *transport* concern, not a parsing one, and
    fixing it at the single point where model output enters the system
    covers `execute_food_lookup`'s nutrition call and every future JSON
    caller for free. It also keeps 03 D9's promise that models swap by
    env var alone -- a parser that only tolerated one provider's
    formatting habits would quietly break that.

    Only ever strips an *outer* fence, so JSON containing backticks in a
    string value is untouched.

    ⚠️ **A fence is not the only thing a model wraps JSON in.** The second
    simulation caught the same failure in a new shape: the reply began
    with a perfectly good object and then carried on with a stray closing
    fence and a paragraph explaining itself --

        {"operations": []}
        ```
        The message "skincare" is too vague to classify...

    `json.loads` fails on that exactly as it failed on the leading fence,
    and the whole message became `Unclassified` again. So this now
    extracts the first complete JSON value rather than only unwrapping a
    fence: whatever a model decides to say *around* its answer, the answer
    itself still arrives. That is the point of doing it at the transport
    layer -- prose habits are a property of the provider, and 03 D9
    promises models swap by env var alone.
    """
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped[3:]
        if stripped[:4].lower() == "json":
            stripped = stripped[4:]
        if stripped.rstrip().endswith("```"):
            stripped = stripped.rstrip()[:-3]
        stripped = stripped.strip()
    extracted = _first_json_object(stripped)
    return extracted if extracted is not None else stripped


def _first_json_object(text: str) -> str | None:
    """The first balanced `{...}` in `text`, or None if there isn't one.

    Brace-counting, but string-aware: a `{`, `}` or escaped quote inside a
    string value must not move the depth, or a note reading
    `"had a burrito {sic}"` would truncate the object mid-way. Scanning
    rather than regex for the same reason -- balanced delimiters are not a
    regular language."""
    start = text.find("{")
    if start == -1:
        return None
    depth, in_string, escaped = 0, False, False
    for index in range(start, len(text)):
        char = text[index]
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
        elif char == '"':
            in_string = not in_string
        elif not in_string:
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return text[start : index + 1]
    return None


def call_openrouter(
    prompt: str, *, client: httpx.Client, json_mode: bool = True, model_env_var: str | None = None
) -> str:
    """One model call -- tries the configured model, then each entry of
    `OPENROUTER_FALLBACKS` in order, so a single provider outage reroutes
    before `bot_ops.classifier`'s own two-attempt retry ever has to fire
    (04 D9). Raises the last error if every model in the list fails.

    `json_mode` gates `response_format: json_object`, which OpenAI-family
    models reject outright (400) unless the prompt itself contains the
    word "json" -- true for `bot_ops.classifier_prompt`'s JSON-shaped
    prompt, false for `notifier_ops.coaching`'s free-prose one. Callers
    that want plain prose back must pass `json_mode=False`, not rely on
    every provider silently ignoring an unmet response_format."""
    api_key = os.environ.get(OPENROUTER_API_KEY_ENV_VAR)
    if not api_key:
        raise RuntimeError(f"required environment variable {OPENROUTER_API_KEY_ENV_VAR} is not set")
    default = os.environ.get(OPENROUTER_MODEL_ENV_VAR, DEFAULT_OPENROUTER_MODEL)
    # A caller-specified model wins; an unset one falls back, so the
    # override is additive and never breaks an existing deployment.
    primary = os.environ.get(model_env_var, default) if model_env_var else default
    fallbacks = [m.strip() for m in os.environ.get(OPENROUTER_FALLBACKS_ENV_VAR, "").split(",") if m.strip()]

    last_error: Exception | None = None
    for model in [primary, *fallbacks]:
        try:
            payload: dict[str, Any] = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
            }
            if json_mode:
                payload["response_format"] = {"type": "json_object"}
            response = client.post(
                OPENROUTER_URL,
                headers={"Authorization": f"Bearer {api_key}"},
                json=payload,
                timeout=30.0,
            )
            response.raise_for_status()
            content = str(response.json()["choices"][0]["message"]["content"])
            return _strip_json_fence(content) if json_mode else content
        except Exception as exc:  # noqa: BLE001 -- try the next fallback model
            last_error = exc
            continue
    assert last_error is not None
    raise last_error


def make_model_caller(
    client: httpx.Client, *, json_mode: bool = True, model_env_var: str | None = None
) -> ModelCaller:
    return lambda prompt: call_openrouter(
        prompt, client=client, json_mode=json_mode, model_env_var=model_env_var
    )


def make_food_model_caller(client: httpx.Client, *, fallback: ModelCaller) -> ModelCaller:
    """The nutrition lookup's caller: `OPENROUTER_FOOD_MODEL` when it is set,
    otherwise `fallback`, the classifier's own caller.

    Moved here from `bot_ops.execute_food_lookup._nutrition_model`, which
    built this client inside `bot_ops`. `bot.py` now builds it once and
    passes it down the capture path as `food_model`."""
    if not os.environ.get(OPENROUTER_FOOD_MODEL_ENV_VAR):
        return fallback
    return make_model_caller(client, model_env_var=OPENROUTER_FOOD_MODEL_ENV_VAR)


# ⚠️ A separate model from the text classifier: `OPENROUTER_MODEL`'s
# mid-tier default does not accept audio at all. `OPENROUTER_VOICE_MODEL`
# is therefore its own setting, and audio tokens price higher than text --
# budget accordingly (04 D9's ~$0.25-1/month covers classification only).
OPENROUTER_VOICE_MODEL_ENV_VAR = "OPENROUTER_VOICE_MODEL"
DEFAULT_VOICE_MODEL = "google/gemini-2.5-flash"


def call_openrouter_audio(messages: list[dict[str, Any]]) -> str:
    """One voice-transcription call: `bot_ops.transcribe.AudioCaller`'s real
    implementation. Moved here from `bot_ops/transcribe.py`, where it was
    the default argument and so put live network code inside `bot_ops`."""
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
