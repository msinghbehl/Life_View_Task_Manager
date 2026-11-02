"""The bot's in-memory state crosses module lines, so each handoff is
tested end to end, from the writer to the reader.

Ticket 126 split `bot.py` into `bot_transport.messages`,
`bot_transport.callbacks` and the process loop. Two values now travel
between them through `bot_transport.state`:

- the ✅ prompt `messages` stores, which the tap in `callbacks` consumes, and
- the chat id an inbound message or tap teaches the notifier's tick in `bot.py`.

Before these tests, every test set `PENDING` or the chat id by hand. Deleting
either write left the whole suite green, which is what a reader holding a
stale copy of the value would also look like.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any

import pytest

import bot
from bot_ops.receipts import ExecutionResult, PendingConfirmation
from bot_transport import callbacks, messages, state


class _FakeTelegram:
    def __init__(self) -> None:
        self.sent: list[tuple[int, str, Any]] = []
        self.answered: list[str] = []

    def send_message(self, chat_id: int, text: str, reply_markup: Any = None, **_: Any) -> None:
        self.sent.append((chat_id, text, reply_markup))

    def answer_callback_query(self, callback_id: str, text: str) -> None:
        self.answered.append(text)


@pytest.fixture(autouse=True)
def _fresh_state(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(state, "PENDING", {})
    monkeypatch.setattr(state, "last_chat_id", None)


def _tap(chat_id: int, data: str) -> dict[str, Any]:
    return {"id": "cb-1", "data": data, "message": {"chat": {"id": chat_id}}}


def test_the_tap_confirms_the_exact_prompt_the_message_sent(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    operation = object()
    pending = PendingConfirmation(operation, "Log it?", proposed_date=date(2026, 9, 1))
    telegram = _FakeTelegram()
    messages.reply_execution_result(telegram, 5, ExecutionResult([], [], [pending]))

    (_, _, keyboard), = telegram.sent
    confirm_data = keyboard["inline_keyboard"][0][0]["callback_data"]
    confirmed: list[tuple[object, date]] = []

    class _Receipt:
        text = "✅ Logged."

    def _confirm(conn: Any, op: object, day: date) -> _Receipt:
        confirmed.append((op, day))
        return _Receipt()

    monkeypatch.setattr(callbacks, "confirm_operation", _confirm)
    callbacks.handle_callback_query(conn, telegram, _tap(5, confirm_data), date(2026, 9, 2))

    assert confirmed == [(operation, date(2026, 9, 1))]
    assert telegram.answered == ["Done."]
    assert state.PENDING == {}, "a confirmation must be consumed, never replayable"


def _run_tick(monkeypatch: pytest.MonkeyPatch, conn: sqlite3.Connection) -> list[int]:
    pushed_to: list[int] = []
    monkeypatch.setattr(
        bot, "run_nightly_checks", lambda conn, now, sender, model: pushed_to.append(sender._chat_id)
    )
    bot._maybe_run_notifier(conn, _FakeTelegram(), lambda _: "", last_check=float("-inf"))
    return pushed_to


def test_an_inbound_message_teaches_the_notifier_where_to_push(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _run_tick(monkeypatch, conn) == [], "no chat known yet, so nowhere to push"
    messages.handle_message(conn, _FakeTelegram(), {"chat": {"id": 77}, "text": "/help"}, lambda _: "")
    assert _run_tick(monkeypatch, conn) == [77]


def test_a_button_tap_teaches_the_notifier_where_to_push(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    callbacks.handle_callback_query(conn, _FakeTelegram(), _tap(88, "confirm:gone"), date(2026, 9, 2))
    assert _run_tick(monkeypatch, conn) == [88]
