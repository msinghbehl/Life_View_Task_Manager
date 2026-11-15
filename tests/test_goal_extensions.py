"""Extend, the permanent slip count, convert_to_dated, and Overdue
(ticket 25; CONTEXT.md "Extend"/"Overdue")."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.goal_extensions import (
    MAX_EXTENSIONS,
    days_until_due,
    extend_goal,
    extensions_for,
    is_overdue,
    slip_count,
)
from core.goals_convert import convert_to_dated
from core.goals import (
    GoalKind,
    GoalStatus,
    create_goal,
    get_goal,
    goal_status,
    mark_achieved,
    mark_missed,
)


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _dated_goal(conn: sqlite3.Connection, target_date: date = date(2027, 1, 1)) -> int:
    return create_goal(conn, _area_id(conn), "Run a marathon", GoalKind.DATED, target_date=target_date)


def _open_ended_goal(conn: sqlite3.Connection) -> int:
    return create_goal(conn, _area_id(conn), "Read more", GoalKind.OPEN_ENDED)


# ---------------------------------------------------------------------------
# extend_goal / slip_count
# ---------------------------------------------------------------------------


class TestExtendGoal:
    def test_extend_appends_a_row_and_moves_the_target_date(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn, date(2027, 1, 1))
        extend_goal(conn, goal_id, date(2027, 2, 1), "needed more time", date(2026, 12, 1))
        row = get_goal(conn, goal_id)
        assert row["target_date"] == "2027-02-01"
        assert slip_count(conn, goal_id) == 1

    def test_reason_is_required(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn, date(2027, 1, 1))
        with pytest.raises(ValueError, match="reason"):
            extend_goal(conn, goal_id, date(2027, 2, 1), "   ", date(2026, 12, 1))

    def test_new_target_date_must_be_later(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn, date(2027, 1, 1))
        with pytest.raises(ValueError, match="later"):
            extend_goal(conn, goal_id, date(2026, 12, 1), "oops", date(2026, 11, 1))

    def test_only_a_dated_goal_can_be_extended(self, conn: sqlite3.Connection):
        goal_id = _open_ended_goal(conn)
        with pytest.raises(ValueError, match="Dated"):
            extend_goal(conn, goal_id, date(2027, 2, 1), "reason", date(2026, 12, 1))

    def test_third_extension_succeeds_fourth_is_refused(self, conn: sqlite3.Connection):
        """Validation gate: the fourth `extend_goal` call is refused
        after three successful ones."""
        goal_id = _dated_goal(conn, date(2027, 1, 1))
        for i in range(MAX_EXTENSIONS):
            new_target = date(2027, 2 + i, 1)
            extend_goal(conn, goal_id, new_target, f"reason {i}", date(2026, 12, 1))

        assert slip_count(conn, goal_id) == MAX_EXTENSIONS

        with pytest.raises(ValueError, match="only Achieved or Missed remain"):
            extend_goal(conn, goal_id, date(2027, 6, 1), "one too many", date(2026, 12, 1))

    def test_slip_count_is_a_genuine_count_fold_and_permanent(self, conn: sqlite3.Connection):
        """Validation gate: slip_count reads back as a genuine COUNT(*)
        fold, never a stored/incrementable column -- exercised functionally
        here; the schema-level proof lives in test_no_stored_counters.py."""
        goal_id = _dated_goal(conn, date(2027, 1, 1))
        assert slip_count(conn, goal_id) == 0
        extend_goal(conn, goal_id, date(2027, 2, 1), "first", date(2026, 12, 1))
        assert slip_count(conn, goal_id) == 1
        extend_goal(conn, goal_id, date(2027, 3, 1), "second", date(2026, 12, 15))
        assert slip_count(conn, goal_id) == 2
        # Directly counting the underlying table agrees exactly.
        raw_count = conn.execute(
            "SELECT COUNT(*) AS n FROM goal_extension WHERE goal_id = ?", (goal_id,)
        ).fetchone()["n"]
        assert raw_count == slip_count(conn, goal_id) == 2

    def test_previous_target_dates_accumulate(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn, date(2027, 1, 1))
        extend_goal(conn, goal_id, date(2027, 2, 1), "first", date(2026, 12, 1))
        extend_goal(conn, goal_id, date(2027, 3, 1), "second", date(2026, 12, 15))
        rows = extensions_for(conn, goal_id)
        assert [r["old_target_date"] for r in rows] == ["2027-01-01", "2027-02-01"]
        assert [r["new_target_date"] for r in rows] == ["2027-02-01", "2027-03-01"]
        assert [r["reason"] for r in rows] == ["first", "second"]

    def test_cannot_extend_a_settled_goal(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn, date(2027, 1, 1))
        mark_achieved(conn, goal_id, date(2026, 12, 1))
        with pytest.raises(ValueError, match="already settled"):
            extend_goal(conn, goal_id, date(2027, 2, 1), "reason", date(2026, 12, 1))


# ---------------------------------------------------------------------------
# convert_to_dated
# ---------------------------------------------------------------------------


class TestConvertToDated:
    def test_converts_and_clears_cadence(self, conn: sqlite3.Connection):
        goal_id = _open_ended_goal(conn)
        convert_to_dated(conn, goal_id, target_date=date(2027, 6, 1), today=date(2026, 9, 1))
        row = get_goal(conn, goal_id)
        assert row["kind"] == "dated"
        assert row["target_date"] == "2027-06-01"
        assert row["review_cadence_days"] is None

    def test_cannot_convert_an_already_dated_goal(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn)
        with pytest.raises(ValueError, match="already Dated"):
            convert_to_dated(conn, goal_id, target_date=date(2027, 6, 1), today=date(2026, 9, 1))


# ---------------------------------------------------------------------------
# Overdue -- nothing auto-closes
# ---------------------------------------------------------------------------


class TestOverdue:
    def test_days_until_due_positive_when_ahead(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn, date(2027, 1, 1))
        assert days_until_due(conn, goal_id, date(2026, 12, 1)) == 31

    def test_days_until_due_is_zero_on_the_due_date(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn, date(2027, 1, 1))
        assert days_until_due(conn, goal_id, date(2027, 1, 1)) == 0

    def test_days_until_due_negative_and_is_overdue_true_once_passed(
        self, conn: sqlite3.Connection
    ):
        """Validation gate: an overdue Dated Goal stays Active with
        is_overdue() == True and a negative countdown -- nothing
        auto-closes."""
        goal_id = _dated_goal(conn, date(2027, 1, 1))
        today = date(2027, 1, 15)
        assert days_until_due(conn, goal_id, today) == -14
        assert is_overdue(conn, goal_id, today) is True
        assert goal_status(conn, goal_id) is GoalStatus.ACTIVE

    def test_open_ended_goal_is_never_overdue(self, conn: sqlite3.Connection):
        goal_id = _open_ended_goal(conn)
        assert is_overdue(conn, goal_id, date(2099, 1, 1)) is False

    def test_open_ended_goal_raises_for_days_until_due(self, conn: sqlite3.Connection):
        goal_id = _open_ended_goal(conn)
        with pytest.raises(ValueError, match="Open-ended"):
            days_until_due(conn, goal_id, date(2026, 9, 1))

    def test_settled_overdue_goal_is_no_longer_overdue(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn, date(2027, 1, 1))
        mark_missed(conn, goal_id, date(2027, 1, 15))
        assert is_overdue(conn, goal_id, date(2027, 2, 1)) is False

    def test_extending_an_overdue_goal_clears_overdue(self, conn: sqlite3.Connection):
        """CONTEXT.md: an extension re-earns the question -- extending
        moves the target forward, so the Goal is no longer overdue."""
        goal_id = _dated_goal(conn, date(2027, 1, 1))
        assert is_overdue(conn, goal_id, date(2027, 1, 15)) is True
        extend_goal(conn, goal_id, date(2027, 3, 1), "slipped", date(2027, 1, 15))
        assert is_overdue(conn, goal_id, date(2027, 1, 15)) is False
