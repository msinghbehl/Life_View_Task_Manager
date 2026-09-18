"""A composed food's portion names the recipe it assumed (82).

⚠️ Reported as *"for milk tea 12oz it didn't pick the calories and protein
right — I added water, tea and milk to make this milk tea, I would say
milk was about 8oz."*

    food 'tea with milk'  "1 cup (240ml) tea with milk"  20 cal · 1 g

The number was not absurd; it was right for a *splash* of milk. The user's
drink was 8 oz of milk — one whole `Milk` portion by their own table
(240 ml, 160 cal, 8 g), so ~162 cal and 8 g.

⚠️ The confirmation gate worked exactly as designed and still did not
help: the ✅ prompt showed "1 cup (240ml) tea with milk", which never says
**how much of it is milk**. The one number that decided the answer was the
one the user could not see. A gate you cannot review is not a gate.
"""
from __future__ import annotations

import json

from bot_ops.execute_food_lookup import _build_lookup_prompt, build_unknown_food_confirmation
from bot_ops.operations import FoodOperation


class TestThePromptDemandsTheAssumption:
    def test_it_asks_for_the_recipe_to_be_stated(self):
        prompt = _build_lookup_prompt("tea with milk")
        assert "assumption" in prompt.lower()

    def test_it_shows_the_milk_tea_failure_as_the_worked_example(self):
        """⚠️ The example is the real, reported failure rather than an
        invented one — a rule with a concrete counter-example attached is
        the one that survives a model swap."""
        prompt = _build_lookup_prompt("tea with milk")
        assert "how much of it is milk" in prompt
        assert "8 oz milk" in prompt


class TestTheAssumptionReachesTheUser:
    """The rule is only worth anything if the portion text actually
    travels to the ✅ prompt, verbatim."""

    def _confirmation(self, portion: str):
        def model(_prompt: str) -> str:
            return json.dumps({"portion": portion, "calories": 162, "protein_mg": 8_000})

        return build_unknown_food_confirmation(
            FoodOperation(food_name="milk tea", quantity="1", occurred_on="2026-09-17"),
            model,
        )

    def test_the_portion_appears_in_the_confirmation(self):
        pending = self._confirmation("1 x 12 oz milk tea (8 oz / 240 ml milk)")
        assert "8 oz / 240 ml milk" in pending.prompt_text

    def test_a_hidden_assumption_would_have_been_invisible(self):
        """⚠️ The counterfactual, asserted deliberately: with the OLD
        portion text the confirmation contains no milk quantity at all,
        which is precisely why tapping ✅ could not catch it."""
        pending = self._confirmation("1 cup (240ml) tea with milk")
        assert "oz" not in pending.prompt_text.lower().split("milk tea")[-1]
        assert "8 oz" not in pending.prompt_text

    def test_the_numbers_are_shown_too(self):
        pending = self._confirmation("1 x 12 oz milk tea (8 oz / 240 ml milk)")
        assert "162" in pending.prompt_text
        assert "8" in pending.prompt_text
