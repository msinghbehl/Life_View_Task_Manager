"""`build_last_call` -- emptiness, at-risk detection, cap at three,
paired-bubble silence."""
from __future__ import annotations

import sqlite3
from datetime import date

from core.allowances import AllowancePeriod, Direction, create_allowance
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.units import Unit
from notifier_ops.last_call import MAX_QUESTIONS, build_last_call
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _daily_habit(conn: sqlite3.Connection, name: str, start: date) -> int:
    return create_habit(
        conn, _area_id(conn), name, ScheduleKind.WEEKDAY_SET, start, weekdays=frozenset(range(7))
    )


class TestEmptiness:
    def test_nothing_at_risk_produces_no_QUESTIONS(self, conn: sqlite3.Connection):
        """⚠️ Changed by ticket 105 / LVTM-0031, deliberately. This used
        to assert `is None` — Last Call stayed silent on the days you did
        everything, so the evening only ever arrived to tell you what you
        were about to lose.

        The half of the rule that still holds is asserted instead: a day
        with nothing at risk produces no QUESTIONS. The push now carries
        the day's reflection, and the questions ride it when there are
        any."""
        habit_id = _daily_habit(conn, "Gym", date(2026, 8, 1))
        log_completion(conn, habit_id, date(2026, 8, 1), date(2026, 8, 1), source=Source.SCRIPT)
        push = build_last_call(conn, date(2026, 8, 1))
        assert push is not None
        assert push.question_bubbles == ()
        assert "showed up" in push.trailer_bubble

    def test_a_not_yet_logged_scheduled_habit_is_at_risk(self, conn: sqlite3.Connection):
        _daily_habit(conn, "Gym", date(2026, 8, 1))
        push = build_last_call(conn, date(2026, 8, 1))
        assert push is not None
        assert len(push.question_bubbles) == 1

    def test_an_unreached_floor_closing_today_is_at_risk(self, conn: sqlite3.Connection):
        create_allowance(
            conn, _area_id(conn, "Fitness"), "Steps", Direction.FLOOR, AllowancePeriod.DAY,
            Unit.COUNT, 5000, date(2026, 8, 1),
        )
        push = build_last_call(conn, date(2026, 8, 1))
        assert push is not None
        assert len(push.question_bubbles) == 1

    def test_a_cap_allowance_never_appears(self, conn: sqlite3.Connection):
        create_allowance(
            conn, _area_id(conn, "Financial"), "Groceries", Direction.CAP, AllowancePeriod.DAY,
            Unit.USD, 5000, date(2026, 8, 1),
        )
        assert build_last_call(conn, date(2026, 8, 1)) is None


class TestCap:
    def test_caps_at_three_questions(self, conn: sqlite3.Connection):
        for i in range(5):
            _daily_habit(conn, f"Habit {i}", date(2026, 8, 1))
        push = build_last_call(conn, date(2026, 8, 1))
        assert push is not None
        assert len(push.question_bubbles) == MAX_QUESTIONS


class TestPairedBubblesAndSilence:
    def test_only_the_context_bubble_buzzes(self, conn: sqlite3.Connection):
        _daily_habit(conn, "Gym", date(2026, 8, 1))
        push = build_last_call(conn, date(2026, 8, 1))
        assert push is not None
        assert push.context_disable_notification is False
        assert push.trailer_disable_notification is True
        for question in push.question_bubbles:
            assert question.disable_notification is True
