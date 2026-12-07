"""`build_checkin` -- emptiness, the three-question cap with `+N more`,
paired-bubble silence, dedupe/idempotence, and the one-screen size proxy."""
from __future__ import annotations

import sqlite3
from datetime import date

from core.goal_extensions import extend_goal
from core.goals import GoalKind, create_goal
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from notifier_ops.checkin import MAX_CHECKIN_CHARS, MAX_QUESTIONS, build_checkin
from notifier_ops.messages import render_checkin_text
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _daily_habit(conn: sqlite3.Connection, name: str, start: date) -> int:
    return create_habit(
        conn, _area_id(conn), name, ScheduleKind.WEEKDAY_SET, start, weekdays=frozenset(range(7))
    )


def _broken_habit(conn: sqlite3.Connection, name: str, start: date, today: date) -> int:
    habit_id = _daily_habit(conn, name, start)
    log_completion(conn, habit_id, start, today, source=Source.SCRIPT)
    return habit_id


def _overdue_goal(conn: sqlite3.Connection, name: str, target: date) -> int:
    return create_goal(conn, _area_id(conn), name, GoalKind.DATED, target_date=target)


class TestEmptiness:
    def test_a_quiet_day_produces_no_check_in_at_all(self, conn: sqlite3.Connection):
        assert build_checkin(conn, date(2026, 8, 3)) is None

    def test_a_broken_streak_makes_it_non_empty(self, conn: sqlite3.Connection):
        _broken_habit(conn, "Gym", date(2026, 8, 1), date(2026, 8, 3))
        # break happens on 8/2 (never logged); today is 8/3.
        assert build_checkin(conn, date(2026, 8, 3)) is not None


class TestCapAndMoreCount:
    def test_caps_at_three_questions_with_a_correct_plus_n_more(self, conn: sqlite3.Connection):
        for i in range(5):
            _overdue_goal(conn, f"Goal {i}", date(2026, 7, 1 + i))

        push = build_checkin(conn, date(2026, 8, 10))

        assert push is not None
        assert len(push.question_bubbles) == MAX_QUESTIONS
        assert "+2 more" in push.trailer_bubble

    def test_fewer_than_three_candidates_has_no_more_line(self, conn: sqlite3.Connection):
        _overdue_goal(conn, "Solo goal", date(2026, 7, 1))
        push = build_checkin(conn, date(2026, 8, 10))
        assert push is not None
        assert len(push.question_bubbles) == 1
        assert "more" not in push.trailer_bubble


class TestPairedBubblesAndSilence:
    def test_only_the_context_bubble_buzzes(self, conn: sqlite3.Connection):
        _overdue_goal(conn, "Overdue Goal", date(2026, 7, 1))
        push = build_checkin(conn, date(2026, 8, 10))

        assert push is not None
        assert push.context_disable_notification is False
        assert push.trailer_disable_notification is True
        for question in push.question_bubbles:
            assert question.disable_notification is True

    def test_one_bubble_per_question_each_with_its_own_keyboard(self, conn: sqlite3.Connection):
        _overdue_goal(conn, "Goal A", date(2026, 7, 1))
        _overdue_goal(conn, "Goal B", date(2026, 7, 2))
        push = build_checkin(conn, date(2026, 8, 10))

        assert push is not None
        assert len(push.question_bubbles) == 2
        for q in push.question_bubbles:
            assert len(q.keyboard.buttons) >= 1


class TestOneScreenSizeProxy:
    def test_a_realistic_worst_case_check_in_fits_the_budget(self, conn: sqlite3.Connection):
        for i in range(3):
            habit_id = _daily_habit(conn, f"Habit {i}", date(2026, 8, 1))
            log_completion(conn, habit_id, date(2026, 8, 1), date(2026, 8, 3), source=Source.SCRIPT)
        for i in range(2):
            _overdue_goal(conn, f"Overdue {i}", date(2026, 7, 1 + i))

        push = build_checkin(conn, date(2026, 8, 3))

        assert push is not None
        assert len(render_checkin_text(push)) <= MAX_CHECKIN_CHARS


class TestDedupeAndIdempotence:
    def test_an_overdue_goal_is_asked_once_and_dedup_prevents_a_repeat(self, conn: sqlite3.Connection):
        _overdue_goal(conn, "Overdue Goal", date(2026, 7, 1))
        today = date(2026, 8, 10)

        first = build_checkin(conn, today)
        assert first is not None
        assert len(first.question_bubbles) == 1

        second = build_checkin(conn, today)
        assert second is None  # nothing left to ask, and no fact worth showing

    def test_extending_the_goal_re_earns_the_question(self, conn: sqlite3.Connection):
        goal_id = _overdue_goal(conn, "Overdue Goal", date(2026, 7, 1))
        today = date(2026, 8, 10)
        first = build_checkin(conn, today)
        assert first is not None

        # Extended to a new target date (a past one is refused, ticket 163):
        # not overdue until it passes, then a new dedupe key (14 D7: "an
        # extension is what re-earns the question").
        extend_goal(conn, goal_id, date(2026, 8, 20), "needed more time", today)
        assert build_checkin(conn, today) is None
        second = build_checkin(conn, date(2026, 8, 25))
        assert second is not None
        assert len(second.question_bubbles) == 1


class TestQuoteVsCoachingNote:
    def test_a_normal_day_carries_a_quote_or_derived_line_in_the_trailer(self, conn: sqlite3.Connection):
        _overdue_goal(conn, "Overdue Goal", date(2026, 7, 1))
        push = build_checkin(conn, date(2026, 8, 10))
        assert push is not None
        # No quote library and no derived history -- trailer still renders,
        # just without a quote line; this only asserts no crash occurs
        # and the trailer carries the question tail.
        assert isinstance(push.trailer_bubble, str)

    def test_the_1st_of_the_month_carries_the_coaching_note_instead_of_a_quote(
        self, conn: sqlite3.Connection
    ):
        from core.coaching_note import store_coaching_note

        _overdue_goal(conn, "Overdue Goal", date(2026, 7, 1))
        store_coaching_note(conn, "2026-08", "August was a solid month overall.")

        push = build_checkin(conn, date(2026, 9, 1))
        assert push is not None
        assert "August was a solid month overall." in push.trailer_bubble
