"""The Review log and Stalled (ticket 25; CONTEXT.md "Review")."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from core.goals_convert import convert_to_dated
from core.goal_reviews import ReviewOutcome, is_stalled, log_review, reviews_for
from core.goals import GoalKind, create_goal


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _open_ended_goal(conn: sqlite3.Connection, cadence_days: int = 30) -> int:
    return create_goal(
        conn, _area_id(conn), "Read more", GoalKind.OPEN_ENDED, review_cadence_days=cadence_days
    )


def _dated_goal(conn: sqlite3.Connection) -> int:
    return create_goal(conn, _area_id(conn), "Run a marathon", GoalKind.DATED, target_date=date(2027, 1, 1))


# ---------------------------------------------------------------------------
# log_review
# ---------------------------------------------------------------------------


class TestLogReview:
    def test_appends_a_review(self, conn: sqlite3.Connection):
        goal_id = _open_ended_goal(conn)
        log_review(conn, goal_id, date(2026, 9, 1), ReviewOutcome.PROGRESS_LOGGED)
        rows = reviews_for(conn, goal_id)
        assert len(rows) == 1
        assert rows[0]["reviewed_on"] == "2026-09-01"
        assert rows[0]["outcome"] == "progress_logged"

    def test_dated_goal_has_no_reviews(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn)
        with pytest.raises(ValueError, match="Dated"):
            log_review(conn, goal_id, date(2026, 9, 1), ReviewOutcome.MISSED)


# ---------------------------------------------------------------------------
# is_stalled -- two missed review windows, derived, never stored
# ---------------------------------------------------------------------------


class TestIsStalled:
    def test_not_stalled_before_any_window_closes(self, conn: sqlite3.Connection):
        goal_id = _open_ended_goal(conn, cadence_days=30)
        assert is_stalled(conn, goal_id, date(2026, 9, 15)) is False

    def test_not_stalled_with_only_one_closed_window_missed(self, conn: sqlite3.Connection):
        """Validation gate: cadence fires on schedule -- one missed
        window alone is not enough to flag Stalled; it takes two."""
        goal_id = _open_ended_goal(conn, cadence_days=30)
        created = _created_date(conn, goal_id)
        # Only the first 30-day window has closed by day 31; the second
        # is still open, so fewer than two windows have closed.
        assert is_stalled(conn, goal_id, created + timedelta(days=31)) is False

    def test_two_consecutive_missed_windows_flags_stalled(self, conn: sqlite3.Connection):
        """Validation gate: two missed reviews flag the Goal Stalled."""
        goal_id = _open_ended_goal(conn, cadence_days=30)
        created = _created_date(conn, goal_id)
        # No reviews logged at all -- both of the first two 30-day
        # windows close missed once 60+ days have passed.
        as_of = created + timedelta(days=61)
        assert is_stalled(conn, goal_id, as_of) is True

    def test_a_review_in_the_most_recent_window_prevents_stalled(self, conn: sqlite3.Connection):
        goal_id = _open_ended_goal(conn, cadence_days=30)
        created = _created_date(conn, goal_id)
        # Log a review inside the second window (days 30-59).
        log_review(conn, goal_id, created + timedelta(days=45), ReviewOutcome.PROGRESS_LOGGED)
        as_of = created + timedelta(days=61)
        assert is_stalled(conn, goal_id, as_of) is False

    def test_a_review_in_every_window_never_stalls(self, conn: sqlite3.Connection):
        goal_id = _open_ended_goal(conn, cadence_days=30)
        created = _created_date(conn, goal_id)
        log_review(conn, goal_id, created + timedelta(days=5), ReviewOutcome.PROGRESS_LOGGED)
        log_review(conn, goal_id, created + timedelta(days=35), ReviewOutcome.PROGRESS_LOGGED)
        log_review(conn, goal_id, created + timedelta(days=65), ReviewOutcome.PROGRESS_LOGGED)
        as_of = created + timedelta(days=95)
        assert is_stalled(conn, goal_id, as_of) is False

    def test_dated_goal_is_never_stalled(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn)
        assert is_stalled(conn, goal_id, date(2099, 1, 1)) is False

    def test_conversion_to_dated_clears_reviews_going_forward(self, conn: sqlite3.Connection):
        """CONTEXT.md: converting to Dated clears the cadence -- once
        converted, is_stalled must read False regardless of any past
        missed review history."""
        goal_id = _open_ended_goal(conn, cadence_days=30)
        created = _created_date(conn, goal_id)
        as_of = created + timedelta(days=61)
        assert is_stalled(conn, goal_id, as_of) is True

        convert_to_dated(conn, goal_id, target_date=as_of + timedelta(days=100), today=as_of)
        assert is_stalled(conn, goal_id, as_of) is False


def _created_date(conn: sqlite3.Connection, goal_id: int) -> date:
    from core.goals import get_goal

    row = get_goal(conn, goal_id)
    return date.fromisoformat(str(row["created_at"])[:10])
