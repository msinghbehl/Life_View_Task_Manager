"""The two real network clients `bot.py` wires up: a lightweight
Telegram Bot API wrapper, and the OpenRouter model caller
`bot_ops.classifier.ModelCaller` expects. Split out of `bot.py` purely to
keep each file under this project's ~300-line convention -- both stay
outside `bot_ops/` deliberately, since `bot_ops/` must contain zero real
network code (see that package's own docstring).

Judgment call: raw `httpx` rather than `python-telegram-bot`/`aiogram`.
This project's own convention is "keep dependencies minimal -- no
over-engineering", and everything this bot needs from Telegram is three
calls (`getUpdates`, `sendMessage`, `answerCallbackQuery`) plus an inline
keyboard payload -- a full framework's job-queue/handler-registration
machinery buys nothing here that a small wrapper doesn't already give,
and it keeps this project on one HTTP library instead of introducing a
second, heavier dependency for three JSON POSTs.
"""
from __future__ import annotations

import os
from typing import Any

import httpx

from bot_ops.classifier import ModelCaller

OPENROUTER_API_KEY_ENV_VAR = "OPENROUTER_API_KEY"
OPENROUTER_MODEL_ENV_VAR = "OPENROUTER_MODEL"
OPENROUTER_FALLBACKS_ENV_VAR = "OPENROUTER_FALLBACKS"
DEFAULT_OPENROUTER_MODEL = "anthropic/claude-3.5-haiku"  # mid-tier, per 04 D9

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
TELEGRAM_API_BASE = "https://api.telegram.org/bot{token}"


def call_openrouter(prompt: str, *, client: httpx.Client) -> str:
    """One classifier attempt's model call -- tries the configured model,
    then each entry of `OPENROUTER_FALLBACKS` in order, so a single
    provider outage reroutes before `bot_ops.classifier`'s own two-attempt
    retry ever has to fire (04 D9). Raises the last error if every model
    in the list fails."""
    api_key = os.environ.get(OPENROUTER_API_KEY_ENV_VAR)
    if not api_key:
        raise RuntimeError(f"required environment variable {OPENROUTER_API_KEY_ENV_VAR} is not set")
    primary = os.environ.get(OPENROUTER_MODEL_ENV_VAR, DEFAULT_OPENROUTER_MODEL)
    fallbacks = [m.strip() for m in os.environ.get(OPENROUTER_FALLBACKS_ENV_VAR, "").split(",") if m.strip()]

    last_error: Exception | None = None
    for model in [primary, *fallbacks]:
        try:
            response = client.post(
                OPENROUTER_URL,
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "response_format": {"type": "json_object"},
                },
                timeout=30.0,
            )
            response.raise_for_status()
            return str(response.json()["choices"][0]["message"]["content"])
        except Exception as exc:  # noqa: BLE001 -- try the next fallback model
            last_error = exc
            continue
    assert last_error is not None
    raise last_error


def make_model_caller(client: httpx.Client) -> ModelCaller:
    return lambda prompt: call_openrouter(prompt, client=client)


class TelegramClient:
    """A ~30-line wrapper over the three Telegram Bot API calls this bot
    needs -- see this module's own docstring for why not a full SDK."""

    def __init__(self, token: str, client: httpx.Client):
        self._base = TELEGRAM_API_BASE.format(token=token)
        self._client = client

    def get_updates(self, offset: int | None, timeout: int = 30) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"timeout": timeout}
        if offset is not None:
            params["offset"] = offset
        response = self._client.get(f"{self._base}/getUpdates", params=params, timeout=timeout + 10)
        response.raise_for_status()
        result: list[dict[str, Any]] = response.json()["result"]
        return result

    def send_message(
        self,
        chat_id: int,
        text: str,
        reply_markup: dict[str, Any] | None = None,
        *,
        disable_notification: bool = False,
    ) -> None:
        """⚠️ Phase 9 addition, additive-only (`disable_notification`
        defaults to `False`, so every phase-8 call site keeps its exact
        prior behaviour unchanged): the Check-in/Last Call paired-bubble
        design needs "only the first bubble buzzes" to actually reach
        Telegram, not just be correct in `notifier_ops`' own data
        (`CheckinPush`/`LastCallPush`'s `silent` flags) -- this is the
        Bot API's own native parameter for exactly that, so no new
        mechanism is needed, only threading the flag through."""
        payload: dict[str, Any] = {"chat_id": chat_id, "text": text}
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        if disable_notification:
            payload["disable_notification"] = True
        self._client.post(f"{self._base}/sendMessage", json=payload, timeout=15.0)

    def answer_callback_query(self, callback_query_id: str, text: str) -> None:
        self._client.post(
            f"{self._base}/answerCallbackQuery",
            json={"callback_query_id": callback_query_id, "text": text},
            timeout=15.0,
        )


def message_link(chat_id: int, message_id: int) -> str:
    """A Telegram deep link that opens this exact message from inside
    the app. Private one-on-one DMs (what this bot only ever has) have no
    universal `https://t.me/...` form the way a supergroup/channel post
    does -- `tg://openmessage` is the documented in-app equivalent, and
    it is enough for 18 D4's "Open in Telegram" hand-off, which only ever
    needs to be tapped from inside Telegram itself."""
    return f"tg://openmessage?chat_id={chat_id}&message_id={message_id}"


def confirmation_keyboard(pending_key: str) -> dict[str, Any]:
    return {
        "inline_keyboard": [
            [
                {"text": "✅ Run", "callback_data": f"confirm:{pending_key}"},
                {"text": "❌ Cancel", "callback_data": f"decline:{pending_key}"},
            ]
        ]
    }
