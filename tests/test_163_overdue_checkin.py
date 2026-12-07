"""Ticket 163 -- the Overdue Check-in states the verdict and can be answered.

Fixture weeks (Pacific Mon-Sun), a descending weight Goal 220.0 -> 200.0 lb,
due Sun 2026-12-07:

    W1  Nov 23-29   2100 2080 2060   mean 2080
    W2  Nov 30-Dec 6  2050 2070 2040   mean 2053.33 -> 2053   <- the verdict week
    W3  Dec 7-13    2030 2010        (the due date's own week: never a verdict)

The LATEST Reading is 2010 (201.0) and the latest of W2 is 2040 (204.0);
the verdict is 205.3, so a "latest Reading" regression reads differently.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any

import pytest

from bot_transport import callbacks, state
from core.goal_readings import add_reading
from core.goals import GoalKind, MeasureKind, create_goal, get_goal
from core.sources import Source
from core.units import Unit
from notifier_ops.answers import CloseGoalProposal, answer_checkin, parse_checkin_callback
from notifier_ops.goal_candidates import overdue_goal_candidates

DUE = date(2026, 12, 7)
TODAY = date(2026, 12, 14)
ROWS = [
    (date(2026, 11, 23), 2100), (date(2026, 11, 25), 2080), (date(2026, 11, 29), 2060),
    (date(2026, 11, 30), 2050), (date(2026, 12, 2), 2070), (date(2026, 12, 4), 2040),
    (date(2026, 12, 7), 2030), (date(2026, 12, 8), 2010),
]


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


def _measured(conn, name, kind, start, target, rows, unit=Unit.POUNDS) -> int:
    goal_id = create_goal(
        conn, _area(conn), name, GoalKind.DATED, target_date=DUE,
        unit=unit, measure_kind=kind, start_value=start, target_value=target,
    )
    for on, amount in rows:
        add_reading(conn, goal_id, amount, on, on, source=Source.WEB)
    return goal_id


def _question(conn: sqlite3.Connection, goal_id: int) -> str:
    (c,) = [c for c in overdue_goal_candidates(conn, TODAY) if c.entity_id == goal_id]
    return c.question_text


class TestTheQuestionStatesTheVerdict:
    def test_a_descending_level_goal_is_short_by(self, conn):
        gid = _measured(conn, "Weight goal", MeasureKind.LEVEL, 2200, 2000, ROWS)
        assert _question(conn, gid) == (
            '"Weight goal" was due Dec 7. Week of Nov 30: avg 205.3 lb vs target 200.0 lb '
            "— short by 5.3.\nAchieved, Extend, or Missed?"
        )

    def test_a_descending_level_goal_below_target_is_met_by(self, conn):
        rows = [(date(2026, 12, 1), 1980), (date(2026, 12, 2), 1960), (date(2026, 12, 8), 2100)]
        gid = _measured(conn, "Weight goal", MeasureKind.LEVEL, 2200, 2000, rows)
        assert "avg 197.0 lb vs target 200.0 lb — met by 3.0." in _question(conn, gid)

    def test_an_ascending_level_goal_is_short_by_the_other_way(self, conn):
        rows = [(date(2026, 12, 1), 1400), (date(2026, 12, 2), 1500), (date(2026, 12, 8), 9000)]
        gid = _measured(conn, "Lift goal", MeasureKind.LEVEL, 1000, 2000, rows)
        assert "avg 145.0 lb vs target 200.0 lb — short by 55.0." in _question(conn, gid)

    def test_an_ascending_level_goal_past_target_is_met_by(self, conn):
        rows = [(date(2026, 12, 1), 2100), (date(2026, 12, 8), 1)]
        gid = _measured(conn, "Lift goal", MeasureKind.LEVEL, 1000, 2000, rows)
        assert "avg 210.0 lb vs target 200.0 lb — met by 10.0." in _question(conn, gid)

    def test_a_sum_goal_states_its_total(self, conn):
        rows = [(date(2026, 11, 20), 30), (date(2026, 12, 1), 50)]
        gid = _measured(conn, "Run far", MeasureKind.SUM, 0, 200, rows, unit=Unit.MINUTES)
        assert _question(conn, gid) == (
            '"Run far" was due Dec 7. Total 80 min vs target 200 min — short by 120.\n'
            "Achieved, Extend, or Missed?"
        )

    def test_an_unmeasured_goal_keeps_todays_text(self, conn):
        gid = create_goal(conn, _area(conn), "Plain", GoalKind.DATED, target_date=DUE)
        assert _question(conn, gid) == '"Plain" is 7 day(s) overdue -- Achieved, Extend, or Missed?'

    def test_a_level_goal_with_no_completed_week_keeps_todays_text(self, conn):
        gid = _measured(conn, "Weight goal", MeasureKind.LEVEL, 2200, 2000, [(DUE, 2000)])
        assert "day(s) overdue" in _question(conn, gid)

    def test_no_button_is_hidden_or_preselected(self):
        from notifier_ops.messages import question_keyboard

        args = [b.callback_data.rsplit(":", 1)[1] for b in question_keyboard("overdue_goal", "goal", 3, "2026-12-07").buttons]
        assert args == ["achieved", "extend", "missed"]


class _FakeTelegram:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.keyboards: list[Any] = []
        self.answered: list[str] = []

    def send_message(self, chat_id: int, text: str, reply_markup: Any = None, **_: Any) -> None:
        self.sent.append(text)
        self.keyboards.append(reply_markup)

    def answer_callback_query(self, callback_id: str, text: str) -> None:
        self.answered.append(text)


@pytest.fixture(autouse=True)
def _fresh_state(monkeypatch):
    monkeypatch.setattr(state, "PENDING", {})
    monkeypatch.setattr(state, "last_chat_id", None)


def _tap(data: str) -> dict[str, Any]:
    return {"id": "cb", "data": data, "message": {"chat": {"id": 5}}}


def _data(goal_id: int, arg: str) -> str:
    return f"checkin:overdue_goal:goal:{goal_id}:2026-12-07:{arg}"


def _cols(conn, gid):
    row = get_goal(conn, gid)
    return row["achieved_at"], row["missed_at"]


@pytest.fixture
def goal(conn) -> int:
    return _measured(conn, "Weight goal", MeasureKind.LEVEL, 2200, 2000, ROWS)


class TestTheAnswers:
    def test_the_first_tap_writes_nothing_and_returns_the_confirm_text(self, conn, goal):
        reply = answer_checkin(conn, parse_checkin_callback(_data(goal, "missed")), TODAY)
        assert isinstance(reply, CloseGoalProposal)
        assert reply.prompt_text == (
            'Close "Weight goal" as Missed? Week of Nov 30 avg 205.3 vs target 200.0. '
            "This can't be undone."
        )
        assert _cols(conn, goal) == (None, None)

    def test_achieved_prompt_names_achieved(self, conn, goal):
        reply = answer_checkin(conn, parse_checkin_callback(_data(goal, "achieved")), TODAY)
        assert reply.prompt_text.startswith('Close "Weight goal" as Achieved?')

    def test_an_unmeasured_goal_prompt_has_no_figure(self, conn):
        gid = create_goal(conn, _area(conn), "Plain", GoalKind.DATED, target_date=DUE)
        reply = answer_checkin(conn, parse_checkin_callback(_data(gid, "missed")), TODAY)
        assert reply.prompt_text == 'Close "Plain" as Missed? This can\'t be undone.'

    def test_extend_answers_in_words_and_writes_nothing(self, conn, goal):
        reply = answer_checkin(conn, parse_checkin_callback(_data(goal, "extend")), TODAY)
        assert isinstance(reply, str)
        assert reply == (
            'To extend, open Life View → Areas → Fitness → "Weight goal" → Close this goal… '
            "→ Extend. It needs a new date and a reason."
        )
        assert _cols(conn, goal) == (None, None)
        assert conn.execute("SELECT COUNT(*) c FROM goal_extension").fetchone()["c"] == 0

    def test_an_already_closed_goal_answers_in_words(self, conn, goal):
        from core.goals import mark_missed

        mark_missed(conn, goal, date(2026, 12, 9))
        reply = answer_checkin(conn, parse_checkin_callback(_data(goal, "achieved")), TODAY)
        assert isinstance(reply, str)
        assert reply == "Already closed as Missed on Dec 9 — nothing changed."
        assert _cols(conn, goal) == (None, "2026-12-09")

    def test_a_missing_goal_answers_in_words(self, conn):
        reply = answer_checkin(conn, parse_checkin_callback(_data(999, "missed")), TODAY)
        assert isinstance(reply, str) and "999" in reply

    def test_review_keeps_its_reply(self, conn):
        reply = answer_checkin(conn, parse_checkin_callback("checkin:review:goal:3:2026-09-20:date"), TODAY)
        assert "needs a date" in reply


class TestTheTransport:
    def _tap_through(self, conn, goal, arg):
        telegram = _FakeTelegram()
        callbacks.handle_callback_query(conn, telegram, _tap(_data(goal, arg)), TODAY)
        return telegram

    def test_the_first_tap_sends_a_confirm_bubble_and_writes_nothing(self, conn, goal):
        telegram = self._tap_through(conn, goal, "missed")
        assert _cols(conn, goal) == (None, None)
        assert telegram.sent[0].startswith('Close "Weight goal" as Missed?')
        assert telegram.keyboards[0] is not None
        assert len(state.PENDING) == 1

    def test_the_tick_writes_missed_and_the_receipt_says_so(self, conn, goal):
        self._tap_through(conn, goal, "missed")
        (key,) = state.PENDING
        telegram = _FakeTelegram()
        callbacks.handle_callback_query(conn, telegram, _tap(f"confirm:{key}"), TODAY)
        assert _cols(conn, goal) == (None, "2026-12-14")
        assert telegram.sent == ['🏁 "Weight goal" closed: Missed.']

    def test_the_tick_writes_achieved(self, conn, goal):
        self._tap_through(conn, goal, "achieved")
        (key,) = state.PENDING
        telegram = _FakeTelegram()
        callbacks.handle_callback_query(conn, telegram, _tap(f"confirm:{key}"), TODAY)
        assert _cols(conn, goal) == ("2026-12-14", None)
        assert telegram.sent[0].startswith('🏁 "Weight goal" closed: Achieved.')

    def test_the_cross_writes_nothing_and_says_so(self, conn, goal):
        self._tap_through(conn, goal, "achieved")
        (key,) = state.PENDING
        telegram = _FakeTelegram()
        callbacks.handle_callback_query(conn, telegram, _tap(f"cancel:{key}"), TODAY)
        assert _cols(conn, goal) == (None, None)
        assert "nothing" in telegram.sent[0].lower()
        assert state.PENDING == {}

    def test_a_tick_after_a_web_close_answers_in_words(self, conn, goal):
        from core.goals import mark_achieved

        self._tap_through(conn, goal, "missed")
        (key,) = state.PENDING
        mark_achieved(conn, goal, date(2026, 12, 10))
        telegram = _FakeTelegram()
        callbacks.handle_callback_query(conn, telegram, _tap(f"confirm:{key}"), TODAY)
        assert _cols(conn, goal) == ("2026-12-10", None)
        assert "Already closed as Achieved" in telegram.sent[0]

    def test_a_malformed_old_payload_answers_in_words(self, conn, goal):
        telegram = _FakeTelegram()
        callbacks.handle_callback_query(conn, telegram, _tap("checkin:overdue_goal:goal:3:achieved"), TODAY)
        assert telegram.answered and "older version" in telegram.answered[0]
        assert _cols(conn, goal) == (None, None)

    def test_the_extend_tap_sends_words_through_the_transport(self, conn, goal):
        telegram = self._tap_through(conn, goal, "extend")
        assert "Close this goal" in telegram.sent[0]
        assert state.PENDING == {}
