"""`core.economy.fold.growth/forgone/lost` -- the whole-database windowed
folds (ticket 26). Includes ⚠️ the disagreement test named as "the reason
this phase exists"."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from fractions import Fraction

import pytest

from core.allowance_log import current_streak as allowance_current_streak
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.economy.fold import forgone, growth, lost
from core.entries import create_entry
from core.goals import GoalKind, create_goal, mark_missed
from core.habit_log import current_streak as habit_current_streak
from core.habit_log import log_completion, void_completion
from core.habits import (
    ScheduleKind,
    correct_schedule,
    create_habit,
    schedule_versions_for,
)
from core.items import Kind, create_item
from core.units import Unit
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _weekday_habit(conn: sqlite3.Connection, start: date, weekdays: frozenset[int]) -> int:
    return create_habit(conn, _area_id(conn), "Gym", ScheduleKind.WEEKDAY_SET, start, weekdays=weekdays)


def _daily_cap(conn: sqlite3.Connection, start: date, bound: int = 2000) -> int:
    return create_allowance(
        conn, _area_id(conn, "Financial"), "Calories", Direction.CAP, AllowancePeriod.DAY,
        Unit.CALORIES, bound, start,
    )


# ---------------------------------------------------------------------------
# ⚠️ The disagreement test -- the reason this phase exists.
# ---------------------------------------------------------------------------


class TestTheDisagreementTest:
    def test_habit_streak_and_xp_window_agree_under_a_backfill(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)  # Monday
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        today = start + timedelta(days=1)

        # Before logging: streak says 0, and growth says 0 for that night.
        assert habit_current_streak(conn, habit_id, today) == 0
        assert growth(conn, start, start, today) == 0

        # Backfill last night's completion.
        log_completion(conn, habit_id, start, today, source=Source.SCRIPT)

        # After the backfill: both the streak fold and the XP window
        # must agree the night was met.
        assert habit_current_streak(conn, habit_id, today) == 1
        assert growth(conn, start, start, today) == 5 * 2
        assert forgone(conn, start, start, today) == 0

    def test_habit_streak_and_xp_window_agree_under_a_correction(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)  # Monday
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        today = start + timedelta(days=8)
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)

        assert habit_current_streak(conn, habit_id, today) == 0  # only Mondays scheduled; next Monday not yet met
        assert growth(conn, start, start, today) == 5 * 2

        # Correction: void the completion -- "it never happened".
        void_completion(conn, habit_id, start, today)

        assert habit_current_streak(conn, habit_id, today) == 0
        assert growth(conn, start, start, today) == 0
        assert forgone(conn, start, start, today) == 5 * 2

    def test_allowance_streak_and_xp_window_agree_under_backfill_and_correction(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 3)
        allowance_id = _daily_cap(conn, start)
        today = start + timedelta(days=1)

        assert allowance_current_streak(conn, allowance_id, today) == 1  # no entry = met for a Cap
        assert growth(conn, start, start, today) == 5 * 2

        entry_id = create_entry(conn, 2500, Unit.CALORIES, start, [allowance_id], today, source=Source.SCRIPT)  # breach it
        assert allowance_current_streak(conn, allowance_id, today) == 0
        assert growth(conn, start, start, today) == 0
        assert forgone(conn, start, start, today) == 5 * 2

        # Correction: void the entry -- back to met.
        from core.entries import void_entry

        void_entry(conn, entry_id, today)
        assert allowance_current_streak(conn, allowance_id, today) == 1
        assert growth(conn, start, start, today) == 5 * 2
        assert forgone(conn, start, start, today) == 0

    def test_habit_schedule_correction_re_folds_both_consistently(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)  # Monday
        habit_id = _weekday_habit(conn, start, frozenset({0, 1}))  # Mon+Tue
        today = start + timedelta(days=2)
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)  # Monday met; Tuesday missed

        # Monday earns 10; Tuesday's break destroys the freshly-banked
        # streak of 1, costing 25% of it (2) -- growth nets the two.
        assert growth(conn, start, start + timedelta(days=1), today) == 5 * 2 - 2
        assert forgone(conn, start, start + timedelta(days=1), today) == 5 * 2

        # Correction: Tuesday was never actually scheduled.
        version_id = schedule_versions_for(conn, habit_id)[0]["id"]
        correct_schedule(conn, habit_id, version_id, today, weekdays=[0])

        assert growth(conn, start, start + timedelta(days=1), today) == 5 * 2
        assert forgone(conn, start, start + timedelta(days=1), today) == 0


class TestRetuningNeverMovesHistory:
    def test_retuning_a_rate_leaves_past_growth_unchanged(self, conn: sqlite3.Connection):
        from core.economy.xp_rates import XpEvent, set_xp_rate

        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        today = start + timedelta(days=1)
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)

        before = growth(conn, start, start, today)
        set_xp_rate(conn, XpEvent.HABIT_COMPLETION, 999, date(2026, 12, 1))
        after = growth(conn, start, start, today)

        assert before == after == 5 * 2

    def test_retuning_a_weight_leaves_past_forgone_unchanged(self, conn: sqlite3.Connection):
        from core.economy.xp_rates import EconomyEntityKind, set_entity_weight

        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        today = start + timedelta(days=1)  # missed

        before = forgone(conn, start, start, today)
        set_entity_weight(conn, EconomyEntityKind.HABIT, habit_id, 3, date(2026, 12, 1))
        after = forgone(conn, start, start, today)

        assert before == after == 5 * 2

    def test_a_future_dated_rate_change_applies_going_forward(self, conn: sqlite3.Connection):
        from core.economy.xp_rates import XpEvent, set_xp_rate

        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        set_xp_rate(conn, XpEvent.HABIT_COMPLETION, 100, date(2026, 8, 10))

        next_monday = start + timedelta(days=7)
        log_completion(conn, habit_id, next_monday, next_monday, source=Source.SCRIPT)
        today = next_monday + timedelta(days=1)

        assert growth(conn, next_monday, next_monday, today) == 100 * 2

    def test_retuning_a_rate_leaves_past_lost_unchanged(self, conn: sqlite3.Connection):
        from core.economy.xp_rates import XpEvent, set_xp_rate

        start = date(2026, 8, 3)  # Monday
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)  # bank a streak of 1
        break_day = start + timedelta(days=7)  # miss the next Monday
        today = break_day + timedelta(days=1)

        before = lost(conn, start, today, today)
        set_xp_rate(conn, XpEvent.HABIT_COMPLETION, 999, date(2026, 12, 1))
        after = lost(conn, start, today, today)

        assert before == after != 0


class TestZeroPriceCases:
    def test_overdue_goal_costs_zero_in_every_fold(self, conn: sqlite3.Connection):
        create_goal(conn, _area_id(conn), "Old goal", GoalKind.DATED, target_date=date(2020, 1, 1))
        today = date(2026, 1, 1)
        assert growth(conn, date(2019, 1, 1), today, today) == 0
        assert forgone(conn, date(2019, 1, 1), today, today) == 0
        assert lost(conn, date(2019, 1, 1), today, today) == 0

    def test_extension_costs_zero(self, conn: sqlite3.Connection):
        from core.goal_extensions import extend_goal

        goal_id = create_goal(conn, _area_id(conn), "Slippery goal", GoalKind.DATED, target_date=date(2026, 6, 1))
        extend_goal(conn, goal_id, date(2026, 9, 1), "life happened", date(2026, 5, 1))
        today = date(2026, 5, 2)
        assert growth(conn, date(2026, 1, 1), today, today) == 0
        assert forgone(conn, date(2026, 1, 1), today, today) == 0

    def test_a_missed_goal_registers_only_in_forgone_never_lost(self, conn: sqlite3.Connection):
        goal_id = create_goal(conn, _area_id(conn), "Missed goal", GoalKind.DATED, target_date=date(2026, 1, 1))
        mark_missed(conn, goal_id, date(2026, 1, 15))
        today = date(2026, 2, 1)
        assert forgone(conn, date(2026, 1, 1), today, today) == 100 * 2
        assert lost(conn, date(2026, 1, 1), today, today) == 0

    def test_a_missed_task_registers_only_in_forgone_never_lost(self, conn: sqlite3.Connection):
        create_item(
            conn, Kind.TASK, "renew passport", _area_id(conn),
            due_date=date(2026, 1, 1), due_date_set_at=date(2025, 12, 1), source=Source.SCRIPT,
        )
        today = date(2026, 2, 1)
        assert forgone(conn, date(2025, 12, 1), today, today) == 5 * 2
        assert lost(conn, date(2025, 12, 1), today, today) == 0


class TestShieldAndPauseCostNothingInEitherFold:
    def test_a_paused_allowance_period_costs_nothing(self, conn: sqlite3.Connection):
        from core.allowance_log import add_pause as add_allowance_pause

        start = date(2026, 8, 3)
        allowance_id = _daily_cap(conn, start)
        add_allowance_pause(conn, allowance_id, start, start, start, source=Source.SCRIPT)
        # A breach that would otherwise forgo -- but the pause exempts
        # it, since "met wins over paused" only applies when it *is*
        # met (core.allowance_log's own rule); a breach covered by a
        # pause reads PAUSED, not FAILED.
        create_entry(conn, 2500, Unit.CALORIES, start, [allowance_id], start, source=Source.SCRIPT)
        today = start + timedelta(days=1)
        assert growth(conn, start, start, today) == 0
        assert forgone(conn, start, start, today) == 0
        assert lost(conn, start, start, today) == 0


class TestLost:
    def test_breaking_a_streak_loses_a_share_of_what_it_banked(self, conn: sqlite3.Connection):
        from core.economy.price import CONSISTENCY_CAP, CONSISTENCY_RATE, streak_break_loss

        start = date(2026, 8, 3)  # Monday
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        d = start
        # Bank 3 met Mondays (below the 10-streak shield milestone).
        for _ in range(3):
            log_completion(conn, habit_id, d, d, source=Source.SCRIPT)
            d += timedelta(days=7)
        break_day = d  # the 4th Monday: miss it, no shield yet.
        today = break_day + timedelta(days=1)

        # ⚠️ LVTM-0030: the 3 banked Mondays price at streak_entered
        # 0, 1, 2 (escalating), not flat -- so the banked total `lost`
        # charges 25% of is itself inflated by Consistency.
        def consistency(s: int) -> Fraction:
            return min(CONSISTENCY_RATE**s, CONSISTENCY_CAP)

        base = Fraction(5 * 2)
        banked = sum(base * consistency(s) for s in range(3))
        expected_loss = round(streak_break_loss(banked))
        assert lost(conn, start, today, today) == -expected_loss
        assert forgone(conn, start, today, today) == 5 * 2  # the missed Monday itself, rounds flat

    def test_no_break_means_zero_loss(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)
        today = start + timedelta(days=1)
        assert lost(conn, start, today, today) == 0

    def test_a_longer_streak_breaks_for_more_than_the_flat_ratio(self, conn: sqlite3.Connection):
        """LVTM-0030: a streak's banked total is inflated by Consistency,
        so `streak_break_loss` (25% of banked) scales with it -- breaking
        a 100-day streak must cost MORE than breaking a 70-day one by
        more than the flat 100:70 ratio, because the banked total itself
        grew super-linearly up to the Consistency cap (streak 70).

        ⚠️ A straight run to streak 70 or 100 passes the shield
        milestones at 10/25/50(/100) and banks up to `SHIELD_CAP` (2)
        held shields -- the very next FAILED period would be absorbed as
        SHIELDED (costing nothing), not a genuine break. `_drain_shields`
        below mirrors `core.period_outcomes.fold_period_outcomes`'s own
        streak/shield bookkeeping just far enough to know which days to
        deliberately skip so the shields are spent on *disposable* misses
        before the real, measured break -- never re-deriving the streak
        or XP math itself, only the yes/no "log a completion today?"
        decision."""
        from core.period_outcomes import SHIELD_CAP, _is_shield_milestone

        def _break_a_streak_of(length: int) -> int:
            start = date(2026, 1, 5)
            habit_id = _weekday_habit(conn, start, frozenset(range(7)))  # every day
            d = start
            streak = 0
            shields_held = 0
            while streak < length:
                log_completion(conn, habit_id, d, d, source=Source.SCRIPT)
                streak += 1
                if shields_held < SHIELD_CAP and _is_shield_milestone(streak):
                    shields_held += 1
                d += timedelta(days=1)
            while shields_held > 0:  # drain every held shield on disposable misses
                shields_held -= 1  # streak holds; no completion logged for `d`
                d += timedelta(days=1)
            break_day = d  # genuinely unshielded: shields_held is now 0
            today = break_day + timedelta(days=1)
            # ⚠️ Narrowed to exactly `break_day` (not `[start, today]`):
            # this helper runs twice against the SAME `conn`, so a wider
            # window on the second call would also pick up the first
            # Habit's own break loss and inflate the comparison.
            return -lost(conn, break_day, break_day, today)

        loss_70 = _break_a_streak_of(70)
        loss_100 = _break_a_streak_of(100)
        assert loss_70 > 0 and loss_100 > 0  # sanity: both are genuine, unshielded breaks

        flat_ratio_loss_100 = Fraction(loss_70) * Fraction(100, 70)
        assert loss_100 > flat_ratio_loss_100


class TestConsistencyReprices:
    """LVTM-0030's Correction/Backfill claim: re-pricing needs no new
    machinery because a Correction changes `streak_after` at every later
    position, and every later price reads it fresh on every call --
    "the new numbers are not a hazard; they are the truth.\""""

    def test_correcting_an_early_day_re_prices_every_later_day_downward(
        self, conn: sqlite3.Connection
    ):
        from core.economy.habit_units import fold_habit_economy

        start = date(2026, 1, 5)  # Monday
        habit_id = _weekday_habit(conn, start, frozenset(range(7)))  # every day
        days = [start + timedelta(days=i) for i in range(40)]
        for d in days:
            log_completion(conn, habit_id, d, d, source=Source.SCRIPT)
        as_of = days[-1] + timedelta(days=1)

        def _base_earn_by_day(fold):
            # The base completion earn is always appended before any
            # milestone bonus sharing the same `.on` date -- take the
            # first event per date to exclude the bonus.
            seen: dict[date, "object"] = {}
            for e in fold.earned:
                seen.setdefault(e.on, e.xp)
            return seen

        before = _base_earn_by_day(fold_habit_economy(conn, habit_id, as_of))

        # Correction: day 10 (index 9) never happened after all.
        void_completion(conn, habit_id, days[9], as_of)

        after = _base_earn_by_day(fold_habit_economy(conn, habit_id, as_of))

        # Days 11-40 (index 10..39) rebuild their Streak from zero instead
        # of continuing from 10 -- every one of them must re-price
        # strictly downward, never merely "disagree".
        for d in days[10:]:
            assert after[d] < before[d], f"{d} did not re-price downward"

        # Days 1-9 (index 0..8), strictly before the corrected day,
        # must be completely untouched.
        for d in days[:9]:
            assert after[d] == before[d]

    def test_a_backfill_on_the_same_fixture_only_ever_adds_never_lowers(
        self, conn: sqlite3.Connection
    ):
        """The Backfill twin of the test above: completing an
        already-closed period LATE only ever adds a new earn at the
        Streak it was actually entered with -- it can never retroactively
        lower an already-priced day, unlike the Correction above."""
        start = date(2026, 1, 5)
        habit_id = _weekday_habit(conn, start, frozenset(range(7)))
        days = [start + timedelta(days=i) for i in range(10)]
        for d in days[:9]:  # log days 1-9, leave day 10 open
            log_completion(conn, habit_id, d, d, source=Source.SCRIPT)
        as_of = days[-1] + timedelta(days=1)

        before = growth(conn, days[0], days[8], as_of)

        # Backfill: day 10 completed late, after the fact.
        log_completion(conn, habit_id, days[9], as_of, source=Source.SCRIPT)

        after = growth(conn, days[0], days[8], as_of)
        assert after == before  # the already-closed window 1-9 is untouched
        assert growth(conn, days[9], days[9], as_of) > 0  # day 10 itself now earns


class TestWindowValidation:
    def test_rejects_since_after_until(self, conn: sqlite3.Connection):
        today = date(2026, 1, 1)
        with pytest.raises(ValueError):
            growth(conn, date(2026, 1, 2), date(2026, 1, 1), today)

    def test_rejects_until_in_the_future(self, conn: sqlite3.Connection):
        today = date(2026, 1, 1)
        with pytest.raises(ValueError):
            growth(conn, date(2025, 1, 1), date(2026, 1, 2), today)


class TestNoLifetimeTotal:
    def test_growth_forgone_lost_all_require_since_and_until(self, conn: sqlite3.Connection):
        import inspect

        for fn in (growth, forgone, lost):
            params = inspect.signature(fn).parameters
            assert "since" in params
            assert "until" in params
            assert "today" in params
