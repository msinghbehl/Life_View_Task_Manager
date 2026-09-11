"""An estimated food's numbers are validated before they are offered (67).

⚠️ The validation is arithmetic and physics, never a second model call:
it costs nothing, cannot itself hallucinate, and catches the failure that
matters — a confident wrong number written into a fold the user then
reads as fact.
"""
from __future__ import annotations

import json

from bot_ops.execute_food_lookup import _lookup_nutrition, _validation_error


class TestTheEnergyConstraint:
    def test_protein_cannot_carry_more_energy_than_the_food_has(self):
        """The load-bearing check. Protein is 4 kcal/g, so 50 g is 200
        calories of energy — it cannot live in a 100-calorie food. A
        model inventing one number rarely keeps the other consistent, so
        this single constraint rejects most invented pairs."""
        assert _validation_error("1 bar", 100, 50_000) is not None

    def test_a_real_shake_passes(self):
        """150 cal / 30 g is 120 calories of protein energy in a
        150-calorie drink — tight, but true of real protein shakes. The
        check must not reject the foods it exists to protect."""
        assert _validation_error("1 can", 150, 30_000) is None

    def test_label_rounding_is_tolerated(self):
        """Both numbers are rounded independently on a real label, so
        protein energy can land slightly over. Rejecting that would fail
        honest products."""
        assert _validation_error("1 scoop", 120, 31_000) is None

    def test_absurd_magnitudes_are_rejected(self):
        assert _validation_error("1 banana", 10_000, 1_000) is not None
        assert _validation_error("1 shake", 2_000, 500_000) is not None

    def test_a_missing_portion_is_rejected(self):
        """An unnamed quantity is the largest source of wrong nutrition —
        "chicken" means nothing without "100 g"."""
        assert _validation_error("", 200, 20_000) is not None

    def test_zero_calorie_foods_are_fine(self):
        assert _validation_error("1 cup", 0, 0) is None


class TestTheRetry:
    def test_a_rejected_answer_is_re_asked_with_the_reason(self):
        """⚠️ Re-asking the same question unchanged mostly re-earns the
        same answer. The complaint must reach the model."""
        prompts: list[str] = []

        def model(prompt: str) -> str:
            prompts.append(prompt)
            if len(prompts) == 1:
                return json.dumps({"portion": "1 bar", "calories": 100, "protein_mg": 50_000})
            return json.dumps({"portion": "1 bar", "calories": 210, "protein_mg": 50_000})

        result = _lookup_nutrition("mystery bar", "1", model)
        assert result == {"portion": "1 bar", "calories": 210, "protein_mg": 50_000}
        assert "rejected" in prompts[1], "the second attempt must say what was wrong"
        assert "previous answer" in prompts[1]

    def test_an_over_cautious_unknown_is_pushed_back_on_once(self):
        """⚠️ This test used to assert the opposite — that an `unknown`
        was never re-asked — and that was wrong in practice.

        "butter chicken biryani" came back unknown on three spellings
        running, not because it is unrecognisable but because it has no
        label and no standard serving, which is true of most of what
        anyone actually eats. One push-back naming the way out
        (decompose it) rescues those."""
        prompts: list[str] = []

        def model(prompt: str) -> str:
            prompts.append(prompt)
            if len(prompts) == 1:
                return json.dumps({"unknown": True})
            return json.dumps({"portion": "half a plate", "calories": 820, "protein_mg": 28_000})

        result = _lookup_nutrition("butter chicken biryani", "1", model)
        assert result is not None and result["calories"] == 820
        assert "Decompose" in prompts[1]

    def test_a_repeated_unknown_is_finally_accepted(self):
        """The honest case survives. Something that genuinely is not food
        says unknown again and becomes a Question — still the right
        answer for it, and better than a fabricated number."""
        def model(prompt: str) -> str:
            return json.dumps({"unknown": True})

        assert _lookup_nutrition("asdfgh", "1", model) is None

    def test_persistently_invalid_numbers_are_never_offered(self):
        """⚠️ The whole point. If it cannot produce a defensible pair, the
        capture becomes a Question — it must never fall back to writing
        the bad numbers anyway."""
        def model(prompt: str) -> str:
            return json.dumps({"portion": "x", "calories": 10, "protein_mg": 90_000})

        assert _lookup_nutrition("nonsense", "1", model) is None
