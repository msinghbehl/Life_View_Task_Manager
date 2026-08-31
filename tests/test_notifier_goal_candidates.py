"""Review-due (prevent tier) and Overdue-Goal (exit tier) candidates."""
from __future__ import annotations

import sqlite3
from datetime import date

from core.goal_extensions import extend_goal
from core.goal_reviews import ReviewOutcome, log_review
from core.goals import GoalKind, create_goal
from notifier_ops.goal_candidates import overdue_goal_candidates, review_candidates
from notifier_ops.stake import Tier


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


class TestOverdueGoalCandidates:
    def test_a_dated_goal_past_target_date_is_an_exit_candidate(self, conn: sqlite3.Connection):
        goal_id = create_goal(
            conn, _area_id(conn), "Run a marathon", GoalKind.DATED, target_date=date(2026, 8, 1)
        )
        candidates = overdue_goal_candidates(conn, date(2026, 8, 10))
        assert len(candidates) == 1
        assert candidates[0].tier is Tier.EXIT
        assert candidates[0].entity_id == goal_id
        assert candidates[0].dedupe_period_start == "2026-08-01"

    def test_not_yet_due_is_not_a_candidate(self, conn: sqlite3.Connection):
        create_goal(conn, _area_id(conn), "Run a marathon", GoalKind.DATED, target_date=date(2026, 9, 1))
        assert overdue_goal_candidates(conn, date(2026, 8, 10)) == []

    def test_slips_exhausted_ranks_above_a_bigger_days_overdue(self, conn: sqlite3.Connection):
        """12 D6 verbatim: slips_exhausted DESC, days_overdue DESC."""
        exhausted = create_goal(
            conn, _area_id(conn), "Exhausted", GoalKind.DATED, target_date=date(2026, 7, 1)
        )
        for i in range(3):
            extend_goal(conn, exhausted, date(2026, 7, 2 + i), f"reason {i}", date(2026, 7, 1))
        barely_overdue = create_goal(
            conn, _area_id(conn), "Barely overdue", GoalKind.DATED, target_date=date(2026, 8, 9)
        )

        candidates = overdue_goal_candidates(conn, date(2026, 8, 10))
        by_id = {c.entity_id: c for c in candidates}

        assert by_id[exhausted].secondary_sort[0] == 1
        assert by_id[barely_overdue].secondary_sort[0] == 0


class TestReviewCandidates:
    def test_an_open_ended_goal_with_no_review_this_window_is_due(self, conn: sqlite3.Connection):
        # created_at 2026-07-01, cadence 30 -> window 1 is [07-01, 07-30].
        # today (07-20) falls inside that still-open window.
        goal_id = create_goal(
            conn, _area_id(conn), "Read more", GoalKind.OPEN_ENDED, review_cadence_days=30
        )
        conn.execute("UPDATE goal SET created_at = ? WHERE id = ?", ("2026-07-01T00:00:00.000000Z", goal_id))
        conn.commit()

        candidates = review_candidates(conn, date(2026, 7, 20))

        assert len(candidates) == 1
        assert candidates[0].tier is Tier.PREVENT
        assert candidates[0].entity_id == goal_id
        assert candidates[0].dedupe_period_start == "2026-07-01"

    def test_a_review_already_logged_this_window_is_not_due(self, conn: sqlite3.Connection):
        goal_id = create_goal(
            conn, _area_id(conn), "Read more", GoalKind.OPEN_ENDED, review_cadence_days=30
        )
        conn.execute("UPDATE goal SET created_at = ? WHERE id = ?", ("2026-07-01T00:00:00.000000Z", goal_id))
        conn.commit()
        log_review(conn, goal_id, date(2026, 7, 10), ReviewOutcome.PROGRESS_LOGGED)

        candidates = review_candidates(conn, date(2026, 7, 20))
        assert candidates == []

    def test_a_second_consecutive_miss_ranks_above_a_first(self, conn: sqlite3.Connection):
        # Both created 2026-07-01, cadence 30: window 1 is [07-01, 07-30]
        # (closed by "today"), window 2 [07-31, 08-29] is the still-open
        # current window "today" (08-05) falls in.
        stalled_risk = create_goal(
            conn, _area_id(conn), "Two misses", GoalKind.OPEN_ENDED, review_cadence_days=30
        )
        conn.execute(
            "UPDATE goal SET created_at = ? WHERE id = ?", ("2026-07-01T00:00:00.000000Z", stalled_risk)
        )
        one_miss = create_goal(
            conn, _area_id(conn), "One miss", GoalKind.OPEN_ENDED, review_cadence_days=30
        )
        conn.execute("UPDATE goal SET created_at = ? WHERE id = ?", ("2026-07-01T00:00:00.000000Z", one_miss))
        conn.commit()
        # `one_miss` reviewed its first (now-closed) window; `stalled_risk` did not.
        log_review(conn, one_miss, date(2026, 7, 15), ReviewOutcome.PROGRESS_LOGGED)

        candidates = review_candidates(conn, date(2026, 8, 5))
        by_id = {c.entity_id: c for c in candidates}

        assert by_id[stalled_risk].secondary_sort[0] == 1
        assert by_id[one_miss].secondary_sort[0] == 0
