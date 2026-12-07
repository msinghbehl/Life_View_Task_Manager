"""Backfill candidates -- a mechanically-detectable FAILED close only
(14 D1's Habit shape, and a Floor Allowance's genuine failure); a Cap
Allowance's "unlogged period closes met" shape is structurally excluded
(this phase's own documented scoping decision)."""
from __future__ import annotations

import sqlite3
from datetime import date

from core.allowances import AllowancePeriod, Direction, create_allowance
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.period_outcomes import FoldedOutcome
from core.units import Unit
from notifier_ops.backfill_candidates import backfill_candidates
from notifier_ops.stake import Tier
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _daily_habit(conn: sqlite3.Connection, name: str, start: date) -> int:
    return create_habit(
        conn, _area_id(conn), name, ScheduleKind.WEEKDAY_SET, start, weekdays=frozenset(range(7))
    )


class TestHabitBackfillCandidates:
    def test_a_broken_unshielded_streak_is_a_repair_candidate(self, conn: sqlite3.Connection):
        habit_id = _daily_habit(conn, "Gym", date(2026, 8, 1))
        log_completion(conn, habit_id, date(2026, 8, 1), date(2026, 8, 2), source=Source.SCRIPT)
        # 8/2 is never logged -- the streak breaks.
        today = date(2026, 8, 3)

        candidates = backfill_candidates(conn, today)

        assert len(candidates) == 1
        assert candidates[0].kind == "backfill_habit"
        assert candidates[0].tier is Tier.REPAIR
        assert candidates[0].entity_id == habit_id
        assert candidates[0].dedupe_period_start == "2026-08-02"

    def test_a_habit_with_no_closed_period_yet_is_not_a_candidate(self, conn: sqlite3.Connection):
        _daily_habit(conn, "Gym", date(2026, 8, 3))
        candidates = backfill_candidates(conn, date(2026, 8, 3))
        assert candidates == []

    def test_a_met_streak_is_not_a_candidate(self, conn: sqlite3.Connection):
        habit_id = _daily_habit(conn, "Gym", date(2026, 8, 1))
        log_completion(conn, habit_id, date(2026, 8, 1), date(2026, 8, 2), source=Source.SCRIPT)
        candidates = backfill_candidates(conn, date(2026, 8, 2))
        assert candidates == []

    def test_a_shielded_break_is_never_a_candidate(self, conn: sqlite3.Connection):
        """A shield only accrues at streak milestones (10/25/50/100) --
        build a 10-day streak, break the 11th day, and confirm the
        shielded break produces no candidate."""
        habit_id = _daily_habit(conn, "Gym", date(2026, 8, 1))
        for offset in range(10):
            log_completion(conn, habit_id, date(2026, 8, 1 + offset), date(2026, 8, 11), source=Source.SCRIPT)
        # day 11 (8/11) is never logged -- shield absorbs it.
        today = date(2026, 8, 12)

        candidates = backfill_candidates(conn, today)

        assert candidates == []


class TestAllowanceBackfillCandidates:
    def test_a_floor_allowance_that_genuinely_fails_is_a_repair_candidate(self, conn: sqlite3.Connection):
        allowance_id = create_allowance(
            conn, _area_id(conn, "Fitness"), "Steps", Direction.FLOOR, AllowancePeriod.DAY,
            Unit.COUNT, 5000, date(2026, 8, 1),
        )
        # No Entry ever logged for 8/1 -- a Floor genuinely fails.
        today = date(2026, 8, 2)

        candidates = backfill_candidates(conn, today)

        assert len(candidates) == 1
        assert candidates[0].kind == "backfill_allowance"
        assert candidates[0].entity_id == allowance_id

    def test_an_unlogged_cap_period_is_structurally_excluded(self, conn: sqlite3.Connection):
        """The scoping decision this phase documents: an unlogged Cap
        period closes MET (zero consumed is trivially under bound), so
        it never produces a FoldedOutcome.FAILED and is therefore never
        detected here at all -- not filtered out, simply invisible,
        exactly as 14 D1 describes and this phase's brief scopes."""
        allowance_id = create_allowance(
            conn, _area_id(conn, "Financial"), "Groceries", Direction.CAP, AllowancePeriod.DAY,
            Unit.USD, 5000, date(2026, 8, 1),
        )
        today = date(2026, 8, 2)

        candidates = backfill_candidates(conn, today)

        assert candidates == []

        # Confirm this is because the close is MET, not because it was
        # filtered -- the underlying fold genuinely settles MET.
        from notifier_ops.period_close import all_last_closes

        closes = [c for c in all_last_closes(conn, today) if c.entity_id == allowance_id]
        assert len(closes) == 1
        assert closes[0].outcome is FoldedOutcome.MET


class TestCompoundBreakSurvivesAMissedWindow:
    def test_two_consecutive_unshielded_failures_both_become_candidates(
        self, conn: sqlite3.Connection
    ):
        """⚠️ Regression test for a real review-fix bug: an earlier
        version of `backfill_candidates` walked only each entity's
        most-recently-closed period (`all_last_closes`). If a Habit
        failed TWO periods in a row before the notifier next ran (e.g.
        the Check-in window was missed entirely on the day of the first
        break), the older break silently stopped existing -- it was
        never a candidate, never recorded in `notifications_sent`, and
        could never resurface, directly contradicting this phase's own
        "a missed window costs nothing, questions reappear tomorrow
        free" guarantee (ticket 30 "Windows"; LVTM-0023 D7's "exclusion
        is deferral, not deletion"). Both 8/2's and 8/3's breaks must
        appear as independently dedupeable candidates on 8/4, not just
        the more recent one."""
        habit_id = _daily_habit(conn, "Gym", date(2026, 8, 1))
        log_completion(conn, habit_id, date(2026, 8, 1), date(2026, 8, 4), source=Source.SCRIPT)
        # 8/2 AND 8/3 are both never logged -- two consecutive breaks,
        # as if the Check-in window that would normally have caught 8/2's
        # break on the morning of 8/3 was missed entirely.
        today = date(2026, 8, 4)

        candidates = backfill_candidates(conn, today)
        habit_candidates = [c for c in candidates if c.entity_id == habit_id]

        period_starts = {c.dedupe_period_start for c in habit_candidates}
        assert period_starts == {"2026-08-02", "2026-08-03"}
        assert all(c.kind == "backfill_habit" and c.tier is Tier.REPAIR for c in habit_candidates)
