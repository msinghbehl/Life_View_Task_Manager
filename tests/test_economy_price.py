"""`core.economy.price` -- the one pricer, the Consistency curve, the one
rounding boundary, and the milestone/streak-break shares (ticket 26,
ticket 59; LVTM-0013, LVTM-0026, LVTM-0030)."""
from __future__ import annotations

import sqlite3
from datetime import date
from fractions import Fraction

import pytest

from core.economy.price import (
    CONSISTENCY_CAP,
    CONSISTENCY_RATE,
    consistency,
    is_milestone_streak,
    milestone_bonus,
    price,
    round_xp,
    streak_break_loss,
)
from core.period_outcomes import _SHIELD_BASE_MILESTONES, _SHIELD_MILESTONE_STEP
from core.economy.xp_rates import EconomyEntityKind


class TestPriceIsOneCodePath:
    """⚠️ The executable proxy for "realized earn and Forgone share one
    code path branching on met": the same (entity, as_of_date) must
    price identically whether `met=True` or `met=False`, because Forgone
    prices exactly what a realized earn would have been worth."""

    @pytest.mark.parametrize(
        "entity_kind",
        [EconomyEntityKind.HABIT, EconomyEntityKind.ALLOWANCE, EconomyEntityKind.GOAL, EconomyEntityKind.TASK],
    )
    def test_met_and_not_met_price_the_same_magnitude(
        self, conn: sqlite3.Connection, entity_kind: EconomyEntityKind
    ):
        as_of = date(2026, 6, 1)
        earned = price(conn, entity_kind, 1, as_of, True)
        forgone = price(conn, entity_kind, 1, as_of, False)
        assert earned == forgone

    def test_met_and_not_met_price_the_same_magnitude_at_a_long_streak(
        self, conn: sqlite3.Connection
    ):
        """⚠️ The mutation-provable proxy for LVTM-0030's load-bearing
        claim: Consistency multiplies on BOTH branches of `met`, not only
        the realized one. Reintroducing the bug (`met`-gating Consistency
        so only the realized branch multiplies by it) makes `earned`
        diverge from `forgone` here -- `streak_entered=40` is the ADR's
        own worked example: "Day 41 of a Streak costs ×1.49 to forgo
        because it pays ×1.49 to meet" (the streak *entered* on day 41 is
        40, one less than the day number -- see LVTM-0030's own receipt
        example)."""
        as_of = date(2026, 6, 1)
        earned = price(conn, EconomyEntityKind.HABIT, 1, as_of, True, streak_entered=40)
        forgone = price(conn, EconomyEntityKind.HABIT, 1, as_of, False, streak_entered=40)
        assert earned == forgone == (5 * 2) * consistency(40)
        assert earned != 5 * 2  # sanity: the streak actually changed the price

    def test_price_returns_an_exact_fraction_never_a_float(self, conn: sqlite3.Connection):
        as_of = date(2026, 6, 1)
        result = price(conn, EconomyEntityKind.HABIT, 1, as_of, True, streak_entered=3)
        assert isinstance(result, Fraction)
        assert not isinstance(result, float)

    def test_streak_entered_defaults_to_zero(self, conn: sqlite3.Connection):
        as_of = date(2026, 6, 1)
        explicit = price(conn, EconomyEntityKind.HABIT, 1, as_of, True, streak_entered=0)
        implicit = price(conn, EconomyEntityKind.HABIT, 1, as_of, True)
        assert explicit == implicit == 5 * 2

    def test_price_rejects_a_negative_streak_entered(self, conn: sqlite3.Connection):
        as_of = date(2026, 6, 1)
        with pytest.raises(ValueError):
            price(conn, EconomyEntityKind.HABIT, 1, as_of, True, streak_entered=-1)

    def test_price_reflects_the_as_of_date_rate_and_weight(self, conn: sqlite3.Connection):
        from core.economy.xp_rates import XpEvent, set_entity_weight, set_xp_rate

        as_of = date(2026, 6, 1)
        before = price(conn, EconomyEntityKind.HABIT, 1, as_of, True)
        set_xp_rate(conn, XpEvent.HABIT_COMPLETION, 50, date(2026, 7, 1))
        set_entity_weight(conn, EconomyEntityKind.HABIT, 1, 3, date(2026, 7, 1))

        unchanged = price(conn, EconomyEntityKind.HABIT, 1, as_of, True)
        assert unchanged == before  # before the retune's effective date

        changed = price(conn, EconomyEntityKind.HABIT, 1, date(2026, 7, 1), True)
        assert changed == 50 * 3


class TestMilestoneAndStreakBreakShares:
    def test_milestone_bonus_is_twenty_percent_of_banked(self):
        assert milestone_bonus(Fraction(100)) == 20

    def test_streak_break_loss_is_twenty_five_percent_of_banked(self):
        assert streak_break_loss(Fraction(100)) == 25

    def test_both_reject_negative_banked_xp(self):
        with pytest.raises(ValueError):
            milestone_bonus(Fraction(-1))
        with pytest.raises(ValueError):
            streak_break_loss(Fraction(-1))

    def test_both_return_an_exact_fraction_never_rounded(self):
        """⚠️ LVTM-0030: under Consistency, `banked_xp` is very rarely a
        whole number. Rounding either share here (e.g. wrapping the
        return in `int(...)`, this module's own pre-ticket-59 shape)
        would round the same money twice before the figure it belongs to
        (`growth`) is produced. Reintroducing `int(...)` around either
        return makes this fail."""
        banked = Fraction(503, 1) + Fraction(1, 3)  # deliberately not a whole number
        bonus = milestone_bonus(banked)
        loss = streak_break_loss(banked)
        assert isinstance(bonus, Fraction) and bonus.denominator != 1
        assert isinstance(loss, Fraction) and loss.denominator != 1
        assert bonus == Fraction(20, 100) * banked
        assert loss == Fraction(25, 100) * banked


class TestConsistencyCurve:
    """`core.economy.price.consistency` -- LVTM-0030's re-pricing factor."""

    def test_day_one_is_unmultiplied(self):
        """The ticket's own title, made executable: a streak entered with
        zero prior periods prices at exactly ×1."""
        assert consistency(0) == Fraction(1, 1)

    def test_streak_zero_and_streak_one_are_not_conflated(self):
        """⚠️ Guards the off-by-one this ADR calls out by name: the
        Streak *entered* (0, for a fresh commitment's first period) and
        the Streak *reached* after meeting it (1) must never be used
        interchangeably. `consistency(0)` is the unmultiplied base;
        `consistency(1)` is already one compounding step up -- the two
        are deliberately NOT equal, which is exactly what would go wrong
        if a caller passed the streak *reached* for the first period
        instead of the streak *entered*."""
        assert consistency(0) == Fraction(1, 1)
        assert consistency(1) == CONSISTENCY_RATE
        assert consistency(0) != consistency(1)

    def test_the_curve_is_strictly_increasing_up_to_the_cap(self):
        values = [consistency(s) for s in range(70)]
        assert values == sorted(values)
        assert len(set(values)) == 70  # every one of the first 70 steps is distinct

    def test_the_cap_binds_at_exactly_seventy(self):
        assert consistency(69) < CONSISTENCY_CAP
        assert consistency(70) == CONSISTENCY_CAP

    def test_the_cap_never_exceeds_double_however_long_the_streak(self):
        for streak in (70, 71, 100, 365, 1000, 10_000):
            assert consistency(streak) == CONSISTENCY_CAP

    def test_rejects_a_negative_streak(self):
        with pytest.raises(ValueError):
            consistency(-1)

    def test_returns_an_exact_fraction_never_a_float(self):
        result = consistency(41)
        assert isinstance(result, Fraction)
        assert not isinstance(result, float)


class TestRoundXp:
    """`core.economy.price.round_xp` -- the one rounding boundary in the
    whole economy (LVTM-0030)."""

    def test_rounds_to_nearest_ties_to_even(self):
        assert round_xp(Fraction(15, 2)) == 8  # 7.5 -> 8 (even)
        assert round_xp(Fraction(5, 2)) == 2  # 2.5 -> 2 (even)
        assert round_xp(Fraction(101, 10)) == 10  # 10.1 -> 10

    def test_exact_integers_pass_through_unchanged(self):
        assert round_xp(Fraction(50, 1)) == 50

    def test_returns_a_plain_int_not_a_fraction(self):
        result = round_xp(Fraction(7, 2))
        assert type(result) is int


class TestOnePercentVisiblePerDay:
    """⚠️ The test named directly in ticket 59: *"Days 1-19 of a 5-XP
    Habit produce distinct growth totals... the test that fails if anyone
    rounds per unit."* `5 * 1.01 = 5.05` truncates to `5` under integer
    arithmetic, so a per-unit-rounding bug keeps every one of the first
    18 days identical to day one's price -- the exact step-function flat
    spot LVTM-0030 exists to remove."""

    def test_days_one_through_nineteen_price_distinctly(self, conn: sqlite3.Connection):
        as_of = date(2026, 6, 1)
        amounts = [
            price(conn, EconomyEntityKind.HABIT, 1, as_of, True, streak_entered=s)
            for s in range(19)
        ]
        assert len(set(amounts)) == 19  # no two of the 19 days tie
        assert amounts == sorted(amounts)  # strictly increasing, never flat


class TestMilestoneThresholdsMirrorPeriodOutcomes:
    """⚠️ `core.economy.price` mirrors `core.period_outcomes`'s private
    shield-milestone constants byte-for-byte, because this phase cannot
    edit that phase-3 file to export them and a milestone XP bonus has
    no business being a phase-3 concept. This test is the structural
    safety net: if the two ever drift, this fails loudly instead of the
    milestone bonus silently firing at the wrong streak length."""

    def test_thresholds_match_period_outcomes_exactly(self):
        for streak in list(_SHIELD_BASE_MILESTONES) + [200, 300, 999, 1000]:
            from core.period_outcomes import _is_shield_milestone

            assert is_milestone_streak(streak) == _is_shield_milestone(streak)

    def test_non_milestone_streaks_agree_too(self):
        from core.period_outcomes import _is_shield_milestone

        for streak in [0, 1, 5, 9, 11, 24, 26, 49, 51, 99, 101, 150, 199, 201]:
            assert is_milestone_streak(streak) == _is_shield_milestone(streak)

    def test_the_step_constant_matches(self):
        assert _SHIELD_MILESTONE_STEP == 100
