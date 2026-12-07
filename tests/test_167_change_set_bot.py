"""Ticket 167 D4: the bot sends each approval request once, and a `cs:` tap
is answered from the database, before `state.PENDING`, so a restart loses
nothing."""
from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any

import pytest

from bot_ops.change_set_approval import send_requested_approvals
from bot_transport import callbacks, state
from core.change_sets.requests import request_approval, unsent_requests
from core.change_sets.store import ProposedLine, propose_change_set, set_line_selected

TODAY = date(2026, 12, 6)
PERSONAL = 5


@pytest.fixture
def set_id(conn: sqlite3.Connection) -> int:
    lines = [
        ProposedLine("task_create", {"area_id": PERSONAL, "body": "Book driving test"}, "you said", "chat"),
        ProposedLine("task_create", {"area_id": PERSONAL, "body": "Renew licence"}, "you said", "chat"),
    ]
    return propose_change_set(conn, "Get driving", lines, TODAY)


class _Sender:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.sent: list[tuple[str, Any]] = []

    def __call__(self, text: str, reply_markup: dict[str, Any]) -> None:
        if self.fail:
            raise OSError("telegram unreachable")
        self.sent.append((text, reply_markup))


class _FakeTelegram:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.answered: list[str] = []

    def send_message(self, chat_id: int, text: str, reply_markup: Any = None, **_: Any) -> None:
        self.sent.append(text)

    def answer_callback_query(self, callback_id: str, text: str = "") -> None:
        self.answered.append(text)


def _tap(data: str) -> dict[str, Any]:
    return {"id": "cb1", "data": data, "message": {"chat": {"id": 42}}}


def _tasks(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT body FROM item")}


def test_sends_each_request_once_and_marks_it_sent(conn, set_id):
    set_line_selected(conn, set_id, 2, False)
    request_id = request_approval(conn, set_id)
    sender = _Sender()
    send_requested_approvals(conn, sender)
    send_requested_approvals(conn, sender)
    assert len(sender.sent) == 1
    text, markup = sender.sent[0]
    assert text == "Get driving\n1 line selected. ✅ approves exactly what the screen showed."
    datas = [button["callback_data"] for row in markup["inline_keyboard"] for button in row]
    assert datas == [f"cs:approve:{request_id}", f"cs:discard:{request_id}"]
    assert unsent_requests(conn) == []


def test_a_failed_send_stays_unsent_and_does_not_raise(conn, set_id, caplog):
    request_approval(conn, set_id)
    send_requested_approvals(conn, _Sender(fail=True))
    assert len(unsent_requests(conn)) == 1
    assert "telegram unreachable" in caplog.text
    sender = _Sender()
    send_requested_approvals(conn, sender)
    assert len(sender.sent) == 1 and unsent_requests(conn) == []


def test_a_cs_tap_with_empty_pending_still_approves(conn, set_id, monkeypatch):
    monkeypatch.setattr(state, "PENDING", {})
    request_id = request_approval(conn, set_id)
    telegram = _FakeTelegram()
    callbacks.handle_callback_query(conn, telegram, _tap(f"cs:approve:{request_id}"), TODAY)
    assert telegram.sent == ["Applied 2 lines."]
    assert _tasks(conn) == {"Book driving test", "Renew licence"}


def test_a_cs_discard_tap(conn, set_id, monkeypatch):
    monkeypatch.setattr(state, "PENDING", {})
    request_id = request_approval(conn, set_id)
    telegram = _FakeTelegram()
    callbacks.handle_callback_query(conn, telegram, _tap(f"cs:discard:{request_id}"), TODAY)
    assert telegram.sent == ["Discarded. Nothing was applied."]
    assert _tasks(conn) == set()


@pytest.mark.parametrize("data", ["cs:approve:x", "cs:apply:1", "cs:approve"])
def test_a_malformed_cs_tap_answers_in_words(conn, data):
    telegram = _FakeTelegram()
    callbacks.handle_callback_query(conn, telegram, _tap(data), TODAY)
    assert telegram.sent == [] and telegram.answered == ["That button is malformed."]


def test_the_poll_loop_drain_sends_to_the_known_chat(conn, set_id, monkeypatch):
    import bot

    request_approval(conn, set_id)
    telegram = _FakeTelegram()
    monkeypatch.setattr(state, "last_chat_id", None)
    bot._send_change_set_approvals(conn, telegram)
    assert telegram.sent == [] and len(unsent_requests(conn)) == 1
    monkeypatch.setattr(state, "last_chat_id", 42)
    bot._send_change_set_approvals(conn, telegram)
    assert telegram.sent[0].startswith("Get driving\n2 lines selected.")
    assert unsent_requests(conn) == []
