"""`core.economy_price` -- the one pricer, and the milestone/streak-break
shares (ticket 26; LVTM-0013, LVTM-0026)."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.economy_price import (
    is_milestone_streak,
    milestone_bonus,
    price,
    streak_break_loss,
)
from core.period_outcomes import _SHIELD_BASE_MILESTONES, _SHIELD_MILESTONE_STEP
from core.xp_rates import EconomyEntityKind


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

    def test_price_reflects_the_as_of_date_rate_and_weight(self, conn: sqlite3.Connection):
        from core.xp_rates import XpEvent, set_entity_weight, set_xp_rate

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
        assert milestone_bonus(100) == 20

    def test_streak_break_loss_is_twenty_five_percent_of_banked(self):
        assert streak_break_loss(100) == 25

    def test_both_reject_negative_banked_xp(self):
        with pytest.raises(ValueError):
            milestone_bonus(-1)
        with pytest.raises(ValueError):
            streak_break_loss(-1)


class TestMilestoneThresholdsMirrorPeriodOutcomes:
    """⚠️ `core.economy_price` mirrors `core.period_outcomes`'s private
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
