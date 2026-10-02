"""`core.economy_habit_units.fold_habit_economy` -- earned/Forgone/loss
events for a single Habit, priced per required completion (ticket 26),
each unit re-priced by Consistency (ticket 59; LVTM-0030)."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from fractions import Fraction

from core.economy_habit_units import fold_habit_economy
from core.economy_price import CONSISTENCY_CAP, CONSISTENCY_RATE, milestone_bonus
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.sources import Source


def _consistency(streak_entered: int) -> Fraction:
    """A from-scratch reimplementation of LVTM-0030's curve, independent
    of `core.economy_price.consistency` -- so these tests prove the
    *formula* the ADR documents, not merely that the implementation
    agrees with itself."""
    return min(CONSISTENCY_RATE**streak_entered, CONSISTENCY_CAP)


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _weekday_habit(conn: sqlite3.Connection, start: date, weekdays: frozenset[int]) -> int:
    return create_habit(conn, _area_id(conn), "Gym", ScheduleKind.WEEKDAY_SET, start, weekdays=weekdays)


def _n_per_week_habit(conn: sqlite3.Connection, start: date, n: int) -> int:
    return create_habit(conn, _area_id(conn), "Gym Nx", ScheduleKind.N_PER_WEEK, start, n_per_week=n)


class TestWeekdaySetPricing:
    def test_a_met_day_earns_one_unit_priced_at_the_base_rate(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)  # Monday
        habit_id = _weekday_habit(conn, start, frozenset({0}))  # Monday only
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)

        fold = fold_habit_economy(conn, habit_id, start + timedelta(days=1))
        assert len(fold.earned) == 1
        assert fold.earned[0].xp == 5 * 2  # base 5 x standard weight 2
        assert fold.earned[0].on == start
        assert fold.forgone == ()

    def test_a_missed_scheduled_day_forgoes_one_unit(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)  # Monday
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        # No completion logged.
        fold = fold_habit_economy(conn, habit_id, start + timedelta(days=1))
        assert fold.earned == ()
        assert len(fold.forgone) == 1
        assert fold.forgone[0].xp == 5 * 2
        assert fold.forgone[0].on == start

    def test_a_non_scheduled_day_neither_earns_nor_forgoes(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)  # Monday
        habit_id = _weekday_habit(conn, start, frozenset({0}))  # Monday only
        fold = fold_habit_economy(conn, habit_id, start + timedelta(days=2))  # thru Wed
        # Only Monday (the 3rd) was scheduled and closed by the 5th.
        assert len(fold.earned) + len(fold.forgone) == 1


class TestNPerWeekPricing:
    def test_partial_week_earns_actual_and_forgoes_the_shortfall(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)  # Monday, anchors the week [Mon..Sun]
        habit_id = _n_per_week_habit(conn, start, n=5)
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)  # Mon
        log_completion(conn, habit_id, start + timedelta(days=2), start + timedelta(days=2), source=Source.SCRIPT)  # Wed
        log_completion(conn, habit_id, start + timedelta(days=4), start + timedelta(days=4), source=Source.SCRIPT)  # Fri

        fold = fold_habit_economy(conn, habit_id, start + timedelta(days=8))
        assert len(fold.earned) == 3  # 3 actual completions, each earns individually
        assert all(e.xp == 5 * 2 for e in fold.earned)
        assert len(fold.forgone) == 2  # 5 - 3 = 2 unfilled slots
        assert all(f.xp == 5 * 2 for f in fold.forgone)
        assert all(f.on == start + timedelta(days=6) for f in fold.forgone)  # priced at period.end

    def test_overshoot_earns_no_extra_beyond_target(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _n_per_week_habit(conn, start, n=2)
        for offset in range(5):  # 5 completions, only 2 required
            log_completion(conn, habit_id, start + timedelta(days=offset), start + timedelta(days=offset), source=Source.SCRIPT)

        fold = fold_habit_economy(conn, habit_id, start + timedelta(days=8))
        assert len(fold.earned) == 2  # capped at target, not 5
        assert fold.forgone == ()  # met -- nothing forgone


class TestPerRequiredCompletionParity:
    """⚠️ The regression test named in the ticket itself: the same
    commitment expressed as a weekday set or as N-per-week must earn
    identically over a comparable span. This is the executable proxy for
    "per required completion, never per period"."""

    def test_five_per_week_weekday_set_and_n_per_week_earn_the_same_total(
        self, conn: sqlite3.Connection
    ):
        # A single week, deliberately kept short of any shield/milestone
        # threshold (10): a milestone bonus is priced off *streak length
        # in periods*, and a weekday-set Habit's periods (365/yr) and an
        # N-per-week Habit's periods (52/yr) are different denominators
        # by construction (LVTM-0004) -- so a milestone bonus is exempt
        # from this parity claim on principle, not merely by omission
        # here. The per-required-completion *base* pricing this test
        # actually targets has no such asymmetry.
        start = date(2026, 8, 3)  # Monday
        weekdays = frozenset({0, 1, 2, 3, 4})  # Mon-Fri, 5 scheduled days/week
        weekday_habit_id = _weekday_habit(conn, start, weekdays)
        n_per_week_habit_id = _n_per_week_habit(conn, start, n=5)

        # Both Habits: every single scheduled/target unit is met, for one
        # full week, on the same 5 weekdays, so both commitments really
        # are "the same effort" over the span.
        for offset in range(7):
            d = start + timedelta(days=offset)
            if d.weekday() in weekdays:
                log_completion(conn, weekday_habit_id, d, d, source=Source.SCRIPT)
                log_completion(conn, n_per_week_habit_id, d, d, source=Source.SCRIPT)

        as_of = start + timedelta(days=7)  # up to but not including the next Monday
        weekday_fold = fold_habit_economy(conn, weekday_habit_id, as_of)
        n_per_week_fold = fold_habit_economy(conn, n_per_week_habit_id, as_of)

        weekday_total = sum(e.xp for e in weekday_fold.earned)
        n_per_week_total = sum(e.xp for e in n_per_week_fold.earned)

        # ⚠️ LVTM-0030 breaks exact magnitude parity between the two
        # schedule shapes, for the identical reason this class's own
        # original comment already exempts the milestone bonus:
        # Consistency is priced off *streak length in periods*, and a
        # weekday-set Habit's periods (one per scheduled day -- 5 this
        # week) are a different denominator than an N-per-week Habit's
        # (one per week -- all 5 completions land inside period index 0,
        # so every one of them prices at `streak_entered=0`). The COUNT
        # parity this class actually guards ("5 units, not 1") still
        # holds exactly; only the magnitude claim this test used to make
        # no longer does, and the two figures below are each computed
        # independently to prove why.
        base = Fraction(5 * 2)  # base rate 5 x standard weight 2
        expected_weekday_total = sum(base * _consistency(s) for s in range(5))
        expected_n_per_week_total = 5 * base * _consistency(0)

        assert weekday_total == expected_weekday_total
        assert n_per_week_total == expected_n_per_week_total == base * 5
        assert weekday_total > n_per_week_total  # Consistency compounds across the 5 daily periods
        assert weekday_fold.forgone == ()
        assert n_per_week_fold.forgone == ()

    def test_per_required_completion_count_still_matches(self, conn: sqlite3.Connection):
        """The actual invariant "per required completion, never per
        period" guarantees: *how many* units are priced, not their total
        magnitude once Consistency (which is priced per-period, see the
        test above) is in play."""
        start = date(2026, 8, 3)
        weekdays = frozenset({0, 1, 2, 3, 4})
        weekday_habit_id = _weekday_habit(conn, start, weekdays)
        n_per_week_habit_id = _n_per_week_habit(conn, start, n=5)
        for offset in range(7):
            d = start + timedelta(days=offset)
            if d.weekday() in weekdays:
                log_completion(conn, weekday_habit_id, d, d, source=Source.SCRIPT)
                log_completion(conn, n_per_week_habit_id, d, d, source=Source.SCRIPT)
        as_of = start + timedelta(days=7)
        assert len(fold_habit_economy(conn, weekday_habit_id, as_of).earned) == 5
        assert len(fold_habit_economy(conn, n_per_week_habit_id, as_of).earned) == 5

    def test_a_flat_per_period_rate_would_have_failed_this_test(self, conn: sqlite3.Connection):
        """Documents the bug this module's docstring names: pricing off
        the single N-per-week *period verdict* rather than per actual
        completion would pay 1x the unit rate for the whole met week,
        while the weekday-set Habit earns 5x for the same week -- a 5:1
        mismatch a flat-per-period pricer would produce and this test
        would have caught."""
        start = date(2026, 8, 3)
        weekdays = frozenset({0, 1, 2, 3, 4})
        n_per_week_habit_id = _n_per_week_habit(conn, start, n=5)
        for offset in range(7):
            d = start + timedelta(days=offset)
            if d.weekday() in weekdays:
                log_completion(conn, n_per_week_habit_id, d, d, source=Source.SCRIPT)

        fold = fold_habit_economy(conn, n_per_week_habit_id, start + timedelta(days=8))
        # Per-required-completion pricing: 5 earned units, not 1.
        assert len(fold.earned) == 5


class TestShieldAndPauseCostNothing:
    def test_a_shielded_weekday_period_earns_and_forgoes_nothing(self, conn: sqlite3.Connection):

        start = date(2026, 1, 5)  # Monday
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        # Bank a streak to a shield milestone (10 Mondays met).
        d = start
        met_days = []
        while len(met_days) < 10:
            if d.weekday() == 0:
                log_completion(conn, habit_id, d, d, source=Source.SCRIPT)
                met_days.append(d)
            d += timedelta(days=1)
        # The 11th Monday: miss it -- a shield should absorb it.
        next_monday = met_days[-1] + timedelta(days=7)

        fold = fold_habit_economy(conn, habit_id, next_monday + timedelta(days=1))
        # 10 earned (the met Mondays) plus the milestone bonus, the 11th
        # neither earns nor forgoes (shielded).
        earned_on_missed_day = [e for e in fold.earned if e.on == next_monday]
        forgone_on_missed_day = [f for f in fold.forgone if f.on == next_monday]
        assert earned_on_missed_day == []
        assert forgone_on_missed_day == []

    def test_a_paused_weekday_period_earns_and_forgoes_nothing(self, conn: sqlite3.Connection):
        from core.habit_log import add_pause

        start = date(2026, 8, 3)  # Monday
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        add_pause(conn, habit_id, start, start, start, source=Source.SCRIPT)  # pause exactly that Monday

        fold = fold_habit_economy(conn, habit_id, start + timedelta(days=1))
        assert fold.earned == ()
        assert fold.forgone == ()


class TestMilestoneBonus:
    def test_reaching_a_milestone_streak_awards_a_bonus_on_top_of_the_completion(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 1, 5)  # Monday
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        d = start
        count = 0
        while count < 10:
            if d.weekday() == 0:
                log_completion(conn, habit_id, d, d, source=Source.SCRIPT)
                count += 1
                last = d
            d += timedelta(days=1)

        fold = fold_habit_economy(conn, habit_id, last + timedelta(days=1))
        # 10 ordinary earns + exactly 1 milestone bonus on the 10th.
        assert len(fold.earned) == 11
        events_on_last_day = [e for e in fold.earned if e.on == last]
        assert len(events_on_last_day) == 2

        # ⚠️ Each of the 10 Mondays prices at its OWN streak-entered
        # Consistency (0..9), not flat -- LVTM-0030. `banked` is the exact
        # sum of all 10 escalating earns; the bonus is 20% of that exact
        # (unrounded) total, and the 10th Monday's own earn is priced at
        # `consistency(9)` (streak entered = 9, the streak after the
        # first 9 Mondays).
        base = Fraction(5 * 2)
        banked_before_bonus = sum(base * _consistency(s) for s in range(10))
        tenth_earn = base * _consistency(9)
        expected_bonus = milestone_bonus(banked_before_bonus)

        assert tenth_earn in [e.xp for e in events_on_last_day]
        assert expected_bonus in [e.xp for e in events_on_last_day]
