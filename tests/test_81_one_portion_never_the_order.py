"""A looked-up portion describes ONE of the food, never the order (81).

⚠️ Reported as *"I sent a voice note saying small simple cookies 4 and I
think it multiplied it by 4 twice."* It did:

    food 'cookie'  portion "4 medium chocolate chip cookies"  560 cal
    entry          4 x cookie                                2240 cal

The lookup prompt ended with *"The user is logging a quantity of 4 of
it"*, so the model sized its portion to the whole order; `write_food_entries`
then multiplied by the quantity a second time.

⚠️ It cut both ways, and the under-count was the quieter one: `butter
chicken biryani` at quantity 0.75 came back as "0.75 of a restaurant
serving", so 0.75 was applied twice — and that food row now permanently
*means* three-quarters of a serving.
"""
from __future__ import annotations

import json

from bot_ops.execute_food_lookup import (
    _build_lookup_prompt,
    _lookup_nutrition,
    _portion_restates_quantity,
)


class TestThePromptCannotLeakTheQuantity:
    def test_the_prompt_takes_no_quantity_at_all(self):
        """⚠️ The structural fix. A prompt that never learns the number
        cannot fold it in — no instruction to obey, nothing to get wrong.
        Asserted on the signature, because an added-back parameter is
        exactly how this would return."""
        import inspect

        assert list(inspect.signature(_build_lookup_prompt).parameters) == ["food_name"]

    def test_no_quantity_appears_in_the_rendered_prompt(self):
        prompt = _build_lookup_prompt("cookie")
        assert "quantity of" not in prompt
        assert "'cookie'" in prompt

    def test_the_prompt_demands_exactly_one(self):
        prompt = _build_lookup_prompt("cookie")
        assert "ONE" in prompt


class TestTheArithmeticBackstop:
    """⚠️ The prompt fix is one model swap away from regressing, and the
    failure is silent — 2240 calories looked like an ordinary entry."""

    def test_a_portion_restating_the_quantity_is_caught(self):
        assert _portion_restates_quantity("4 medium chocolate chip cookies", "4") is True

    def test_the_fractional_case_is_caught_too(self):
        """The biryani direction — an under-count, which nobody notices."""
        assert _portion_restates_quantity("0.75 of a restaurant serving", "0.75") is True

    def test_a_singular_portion_passes(self):
        assert _portion_restates_quantity("1 medium cookie (40g)", "4") is False

    def test_a_portion_leading_with_another_number_is_not_suspicious(self):
        """⚠️ Compares against the REQUESTED quantity, never "does it start
        with 1". These are all correct portions that lead with a different
        number, and a start-with-1 rule would reject every one of them."""
        for portion in ("100g cooked breast", "240 ml", "5", "150 g", "86 g"):
            assert _portion_restates_quantity(portion, "1") is False
            assert _portion_restates_quantity(portion, "2") is False

    def test_quantity_one_is_never_flagged(self):
        """A portion of "1 cookie" for a quantity of 1 is exactly right —
        flagging it would reject the single most common case in the file."""
        assert _portion_restates_quantity("1 cookie", "1") is False

    def test_an_unparseable_quantity_does_not_crash_or_flag(self):
        assert _portion_restates_quantity("1 cookie", "") is False
        assert _portion_restates_quantity("1 cookie", "lots") is False


class TestTheRetryPath:
    def test_a_quantity_restating_portion_is_re_asked_not_rescaled(self):
        """⚠️ Re-asked, never silently divided down. The portion text is
        what gets stored and shown on the ✅ prompt, so rescaling the
        numbers under a portion still reading "4 medium cookies" would be
        a different lie — and the food row would carry that wrong identity
        into every future log of it."""
        prompts: list[str] = []

        def model(prompt: str) -> str:
            prompts.append(prompt)
            if len(prompts) == 1:
                return json.dumps(
                    {"portion": "4 medium cookies", "calories": 560, "protein_mg": 6_000}
                )
            return json.dumps({"portion": "1 small plain cookie", "calories": 60, "protein_mg": 700})

        result = _lookup_nutrition("cookie", "4", model)
        assert result == {"portion": "1 small plain cookie", "calories": 60, "protein_mg": 700}
        assert len(prompts) == 2, "the first answer must have been rejected"
        assert "describes 4 of them" in prompts[1]
        assert "exactly ONE" in prompts[1]

    def test_a_good_first_answer_costs_only_one_call(self):
        """The guard must not add a round trip to the normal path."""
        prompts: list[str] = []

        def model(prompt: str) -> str:
            prompts.append(prompt)
            return json.dumps({"portion": "1 small plain cookie", "calories": 60, "protein_mg": 700})

        assert _lookup_nutrition("cookie", "4", model) is not None
        assert len(prompts) == 1
