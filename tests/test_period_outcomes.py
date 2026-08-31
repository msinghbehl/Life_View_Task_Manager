"""The shared period-outcome fold (LVTM-0004) — the highest-value test
suite in the project so far, per ticket 24's own testing notes.

Table-driven and generated-sequence tests, run purely against
`fold_period_outcomes` with no database at all: this module is supposed
to know nothing about Habits or Allowances, so its tests construct raw
`RawOutcome` sequences directly. The cross-entity proof that Habit and
Allowance both consume this fold *unmodified* lives in
`tests/test_cross_entity_period_fold.py`, since proving that requires the
database-backed entity modules this file deliberately does not import.
"""
from __future__ import annotations

import random

import pytest

from core.period_outcomes import (
    SHIELD_CAP,
    FoldedOutcome,
    RawOutcome,
    fold_period_outcomes,
)

MET = RawOutcome.MET
FAILED = RawOutcome.FAILED
PAUSED = RawOutcome.PAUSED


# ---------------------------------------------------------------------------
# Streak — consecutive met/shielded periods, reset to zero on a real
# failure, held (not advanced) across a paused period.
# ---------------------------------------------------------------------------


class TestStreak:
    def test_empty_sequence_has_zero_streak_and_zero_best(self):
        result = fold_period_outcomes([])
        assert result.current_streak == 0
        assert result.best_streak == 0
        assert result.shields_held == 0
        assert result.outcomes == ()

    def test_all_met_streak_counts_every_period(self):
        result = fold_period_outcomes([MET] * 5)
        assert result.current_streak == 5
        assert result.best_streak == 5
        assert result.outcomes == (FoldedOutcome.MET,) * 5

    def test_a_failure_resets_the_streak_to_zero(self):
        result = fold_period_outcomes([MET, MET, MET, FAILED])
        assert result.current_streak == 0
        assert result.outcomes[-1] is FoldedOutcome.FAILED

    def test_streak_resumes_after_a_reset(self):
        result = fold_period_outcomes([MET, MET, FAILED, MET])
        assert result.current_streak == 1

    def test_paused_period_holds_the_streak_unchanged(self):
        result = fold_period_outcomes([MET, MET, PAUSED, MET])
        assert result.outcomes == (
            FoldedOutcome.MET,
            FoldedOutcome.MET,
            FoldedOutcome.PAUSED,
            FoldedOutcome.MET,
        )
        # Streak: 1, 2, held at 2, 3 -- paused neither breaks nor extends.
        assert result.streak_after == (1, 2, 2, 3)
        assert result.current_streak == 3

    def test_leading_pause_before_any_met_period_holds_at_zero(self):
        result = fold_period_outcomes([PAUSED, PAUSED, MET])
        assert result.streak_after == (0, 0, 1)
        assert result.current_streak == 1

    def test_best_is_the_max_of_the_trajectory_not_the_final_value(self):
        result = fold_period_outcomes([MET, MET, MET, FAILED, MET])
        assert result.current_streak == 1
        assert result.best_streak == 3

    def test_strict_reset_no_automatic_forgiveness(self):
        """A real (non-shielded) failure always resets to zero, even one
        period after a long streak."""
        result = fold_period_outcomes([MET] * 9 + [FAILED])
        assert result.current_streak == 0
        assert result.best_streak == 9


# ---------------------------------------------------------------------------
# Shields — earned at 10/25/50/100/200/..., capped at two held, spending
# holds (never advances) the streak for the shielded period.
# ---------------------------------------------------------------------------


class TestShields:
    def test_first_milestone_earns_the_first_shield(self):
        result = fold_period_outcomes([MET] * 10)
        assert result.shields_held == 1

    @pytest.mark.parametrize("milestone", [25, 50, 100, 200, 300, 400])
    def test_a_second_milestone_in_the_same_run_saturates_the_cap(
        self, milestone: int
    ):
        """Climbing straight through 10 *and* a later milestone in one
        ascending run earns a second shield — but never a third, since
        the cap is two (CONTEXT.md "Shield": "hold at most two")."""
        result = fold_period_outcomes([MET] * milestone)
        assert result.shields_held == SHIELD_CAP

    @pytest.mark.parametrize("streak_length", [1, 5, 9])
    def test_no_shield_earned_before_the_first_milestone(self, streak_length: int):
        result = fold_period_outcomes([MET] * streak_length)
        assert result.shields_held == 0

    @pytest.mark.parametrize("streak_length", [11, 24])
    def test_shields_held_unchanged_between_the_first_and_second_milestone(
        self, streak_length: int
    ):
        result = fold_period_outcomes([MET] * streak_length)
        assert result.shields_held == 1

    @pytest.mark.parametrize("streak_length", [26, 49, 99, 101, 199])
    def test_shields_held_stays_capped_past_the_second_milestone(
        self, streak_length: int
    ):
        result = fold_period_outcomes([MET] * streak_length)
        assert result.shields_held == SHIELD_CAP

    def test_a_shield_is_spent_automatically_on_the_next_failure(self):
        sequence = [MET] * 10 + [FAILED]
        result = fold_period_outcomes(sequence)
        assert result.outcomes[-1] is FoldedOutcome.SHIELDED
        assert result.shielded_period_indices == (10,)
        assert result.shields_held == 0

    def test_spending_a_shield_holds_the_streak_rather_than_advancing_it(self):
        sequence = [MET] * 10 + [FAILED]
        result = fold_period_outcomes(sequence)
        # Streak sat at 10 after the 10th met period; the shielded period
        # holds it at 10 rather than resetting to 0 or advancing to 11.
        assert result.streak_after[-1] == 10
        assert result.current_streak == 10

    def test_shield_cap_is_two_a_third_earn_attempt_is_a_no_op(self):
        # Reach 10 (earn #1), reach 25 (earn #2), reach 50 (would be #3,
        # refused by the cap).
        sequence = [MET] * 50
        result = fold_period_outcomes(sequence)
        assert result.shields_held == SHIELD_CAP

    def test_two_held_shields_can_each_absorb_one_failure(self):
        sequence = [MET] * 25 + [FAILED, FAILED]
        result = fold_period_outcomes(sequence)
        assert result.outcomes[-2:] == (FoldedOutcome.SHIELDED, FoldedOutcome.SHIELDED)
        assert result.shields_held == 0
        # Streak held at 25 across both shielded periods.
        assert result.current_streak == 25

    def test_a_third_consecutive_failure_with_no_shields_left_resets(self):
        sequence = [MET] * 25 + [FAILED, FAILED, FAILED]
        result = fold_period_outcomes(sequence)
        assert result.outcomes[-1] is FoldedOutcome.FAILED
        assert result.current_streak == 0

    def test_a_new_shield_can_be_earned_after_a_real_reset(self):
        # 10 mets earns shield #1, spent on the first failure (shielded,
        # streak holds at 10). A second, consecutive failure has no
        # shield left to spend, so it is a real failure and streak resets
        # to 0. Climbing back to 10 earns a fresh shield, spent on the
        # final failure.
        sequence = [MET] * 10 + [FAILED, FAILED] + [MET] * 10 + [FAILED]
        result = fold_period_outcomes(sequence)
        assert result.outcomes[10] is FoldedOutcome.SHIELDED
        assert result.outcomes[11] is FoldedOutcome.FAILED
        assert result.streak_after[11] == 0
        assert result.shielded_period_indices == (10, 22)
        assert result.shields_held == 0

    def test_milestone_reached_exactly_once_per_ascending_run(self):
        """Holding at a milestone (via a shield spend) must never
        re-trigger a second earn for the same value."""
        sequence = [MET] * 10 + [FAILED] * 1  # streak holds at 10, shielded
        result = fold_period_outcomes(sequence)
        assert result.shields_held == 0  # spent, not re-earned while holding


# ---------------------------------------------------------------------------
# Paused — never earns or spends a shield, never breaks or extends streak.
# ---------------------------------------------------------------------------


class TestPaused:
    def test_paused_period_is_recorded_as_paused(self):
        result = fold_period_outcomes([MET, PAUSED])
        assert result.outcomes[-1] is FoldedOutcome.PAUSED

    def test_paused_period_never_earns_a_shield(self):
        # A streak of 9 then a pause: if pause incorrectly counted toward
        # a milestone, streak would misreport 10. It must not.
        result = fold_period_outcomes([MET] * 9 + [PAUSED])
        assert result.shields_held == 0
        assert result.streak_after[-1] == 9

    def test_paused_period_never_spends_a_shield(self):
        sequence = [MET] * 10 + [PAUSED, FAILED]
        result = fold_period_outcomes(sequence)
        # Shield earned at 10 must still be available to absorb the
        # later FAILED, proving the intervening PAUSED did not spend it.
        assert result.outcomes[-1] is FoldedOutcome.SHIELDED


# ---------------------------------------------------------------------------
# Generated-sequence property tests — invariants that must hold for
# arbitrary sequences, not just handpicked ones.
# ---------------------------------------------------------------------------


def _random_sequences(count: int, max_length: int, seed: int) -> list[list[RawOutcome]]:
    rng = random.Random(seed)
    sequences = []
    for _ in range(count):
        length = rng.randint(0, max_length)
        sequences.append([rng.choice([MET, FAILED, PAUSED]) for _ in range(length)])
    return sequences


class TestGeneratedSequenceInvariants:
    @pytest.mark.parametrize("sequence", _random_sequences(200, 60, seed=20260830))
    def test_streak_is_never_negative(self, sequence: list[RawOutcome]):
        result = fold_period_outcomes(sequence)
        assert result.current_streak >= 0
        assert all(s >= 0 for s in result.streak_after)

    @pytest.mark.parametrize("sequence", _random_sequences(200, 60, seed=20260830))
    def test_shields_held_never_exceeds_cap_or_goes_negative(
        self, sequence: list[RawOutcome]
    ):
        result = fold_period_outcomes(sequence)
        assert 0 <= result.shields_held <= SHIELD_CAP

    @pytest.mark.parametrize("sequence", _random_sequences(200, 60, seed=20260830))
    def test_best_streak_is_at_least_the_current_streak(
        self, sequence: list[RawOutcome]
    ):
        result = fold_period_outcomes(sequence)
        assert result.best_streak >= result.current_streak

    @pytest.mark.parametrize("sequence", _random_sequences(200, 60, seed=20260830))
    def test_outcomes_length_matches_input_length(self, sequence: list[RawOutcome]):
        result = fold_period_outcomes(sequence)
        assert len(result.outcomes) == len(sequence)
        assert len(result.streak_after) == len(sequence)

    @pytest.mark.parametrize("sequence", _random_sequences(200, 60, seed=20260830))
    def test_a_paused_input_never_becomes_a_shielded_or_met_output(
        self, sequence: list[RawOutcome]
    ):
        result = fold_period_outcomes(sequence)
        for raw, folded in zip(sequence, result.outcomes):
            if raw is PAUSED:
                assert folded is FoldedOutcome.PAUSED

    @pytest.mark.parametrize("sequence", _random_sequences(200, 60, seed=20260830))
    def test_a_met_input_always_becomes_a_met_output(self, sequence: list[RawOutcome]):
        result = fold_period_outcomes(sequence)
        for raw, folded in zip(sequence, result.outcomes):
            if raw is MET:
                assert folded is FoldedOutcome.MET

    @pytest.mark.parametrize("sequence", _random_sequences(200, 60, seed=20260830))
    def test_a_failed_input_becomes_failed_or_shielded_never_anything_else(
        self, sequence: list[RawOutcome]
    ):
        result = fold_period_outcomes(sequence)
        for raw, folded in zip(sequence, result.outcomes):
            if raw is FAILED:
                assert folded in (FoldedOutcome.FAILED, FoldedOutcome.SHIELDED)

    @pytest.mark.parametrize("sequence", _random_sequences(200, 60, seed=20260830))
    def test_streak_after_a_shielded_period_equals_streak_before_it(
        self, sequence: list[RawOutcome]
    ):
        result = fold_period_outcomes(sequence)
        for index in result.shielded_period_indices:
            before = result.streak_after[index - 1] if index > 0 else 0
            assert result.streak_after[index] == before

    def test_calling_twice_on_the_same_sequence_is_deterministic(self):
        """Idempotency of the pure fold itself — running it twice must
        never behave like spending two shields for one period, since the
        function has no memory between calls (LVTM-0006)."""
        sequence = [MET] * 10 + [FAILED, MET, MET]
        first = fold_period_outcomes(sequence)
        second = fold_period_outcomes(sequence)
        assert first == second


# ---------------------------------------------------------------------------
# The module boundary itself — the ticket's second named risk.
# ---------------------------------------------------------------------------


def test_module_imports_no_entity_module():
    """Static regression guard: `core/period_outcomes.py` must never
    *import* `core.habits` or `core.allowances` — it is owned by neither
    (LVTM-0004's "Further Notes"). Parsed with `ast` rather than a
    substring search, since the module's own docstring necessarily
    mentions both names in prose."""
    import ast
    import inspect

    import core.period_outcomes as module

    tree = ast.parse(inspect.getsource(module))
    imported_modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_modules.add(node.module)

    assert "core.habits" not in imported_modules
    assert "core.allowances" not in imported_modules
