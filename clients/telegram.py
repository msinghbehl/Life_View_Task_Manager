"""The Telegram Bot API, wrapped: `TelegramClient` plus the two payload
helpers the bot sends with every capture prompt.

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

from typing import Any

import httpx

TELEGRAM_API_BASE = "https://api.telegram.org/bot{token}"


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

    def download_file(self, file_id: str) -> bytes:
        """Fetch a Telegram-hosted file's bytes -- two calls, because the
        Bot API never hands back content directly: `getFile` resolves a
        `file_id` to a short-lived `file_path`, which is then fetched from
        a *different* host prefix (`/file/bot<token>/`, not `/bot<token>/`).

        Voice capture (04's "voice needs no new design") is the only
        caller: a spoken message has to become bytes before
        `bot_ops.transcribe` can turn it into the same text the typed
        capture path already handles. Telegram caps Bot API downloads at
        20MB, far above any voice note, so no streaming is needed."""
        response = self._client.get(
            f"{self._base}/getFile", params={"file_id": file_id}, timeout=15.0
        )
        response.raise_for_status()
        file_path = response.json()["result"]["file_path"]
        # `self._base` is ".../bot<token>"; the download host inserts
        # `/file` before it, so rebuild rather than string-append.
        download_url = self._base.replace("https://api.telegram.org/", "https://api.telegram.org/file/", 1)
        file_response = self._client.get(f"{download_url}/{file_path}", timeout=60.0)
        file_response.raise_for_status()
        return file_response.content


def message_link(chat_id: int, message_id: int) -> str:
    """A Telegram deep link that opens this exact message from inside
    the app. Private one-on-one DMs (what this bot only ever has) have no
    universal `https://t.me/...` form the way a supergroup/channel post
    does -- `tg://openmessage` is the documented in-app equivalent, and
    it is enough for 18 D4's "Open in Telegram" hand-off, which only ever
    needs to be tapped from inside Telegram itself."""
    return f"tg://openmessage?chat_id={chat_id}&message_id={message_id}"


def buttons_keyboard(buttons: tuple[tuple[str, str], ...]) -> dict[str, Any] | None:
    """One button per row for `(label, callback_data)` pairs, or `None`
    so a reply with no buttons is sent exactly as before."""
    if not buttons:
        return None
    return {"inline_keyboard": [[{"text": label, "callback_data": data}] for label, data in buttons]}


def confirmation_keyboard(pending_key: str) -> dict[str, Any]:
    return {
        "inline_keyboard": [
            [
                {"text": "✅ Run", "callback_data": f"confirm:{pending_key}"},
                {"text": "❌ Cancel", "callback_data": f"decline:{pending_key}"},
            ]
        ]
    }
