"""A stated measurement reaches the lookup (ticket 93).

> *"I tried to add a log for fried chicken around 50g per piece, 3 pieces
> and I don't think it logged this accurately."*

```
said:    "around 50g per piece", 3 pieces
learned: "boneless fried chicken"  ->  1 piece (~100g), 320 cal
logged:  3 x 320                   =   960 cal · 75 g
```

⚠️ Two faults, and the second is the more surprising one:

1. The **50g was discarded**. The user supplied the single most decisive
   fact about the food and nothing downstream could recover it — ticket
   81 removed the quantity from the lookup prompt (rightly), so
   `food_name` is now the *only* channel a size can travel through.
2. **"boneless" was invented.** Ticket 68 forbade *dropping* a
   qualifier; nothing forbade *adding* one, and an added word narrows the
   food to something the user never described, which is then looked up as
   though they had.
"""
from __future__ import annotations

from datetime import date

import pytest

from bot_ops.classifier_prompt import build_prompt, load_context

TODAY = date(2026, 9, 19)


def _prompt(conn) -> str:
    return build_prompt(load_context(conn), "anything", TODAY)


class TestTheRuleIsStated:
    def test_a_measurement_must_be_carried_into_the_name(self, conn):
        assert "stated MEASUREMENT is the strongest qualifier" in _prompt(conn)

    def test_the_worked_example_is_the_real_failure(self, conn):
        """⚠️ The reported case, not an invented one — a rule carrying a
        concrete counter-example is the one that survives a model swap."""
        p = _prompt(conn)
        assert "fried chicken portion (50g) " in p
        assert "a 100g piece is DOUBLE a 50g one" in p

    def test_it_says_why_dropping_it_is_unrecoverable(self, conn):
        """The reason matters more than the instruction: after ticket 81
        the name is the ONLY channel a size can travel through."""
        assert "nothing later knows which was eaten" in _prompt(conn)

    def test_inventing_a_qualifier_is_forbidden(self, conn):
        p = _prompt(conn)
        assert "Never invent a qualifier that was not said" in p
        assert "is not \"boneless fried chicken\"" in p

    @pytest.mark.parametrize("example", ["8oz", "500ml", "30g"])
    def test_weight_volume_and_size_are_all_covered(self, conn, example):
        """One example would leave the rule looking like it was about
        grams specifically."""
        assert example in _prompt(conn)


class TestTheOlderRulesStillHold:
    """⚠️ The new rule sits beside three earlier ones in the same block,
    and a prompt edit is exactly where an older instruction quietly gets
    clipped."""

    def test_size_and_style_words_are_still_kept(self, conn):
        assert "Size and style words are qualifiers too" in _prompt(conn)

    def test_a_compound_dish_is_still_one_food(self, conn):
        assert "A compound dish name is ONE food" in _prompt(conn)

    def test_a_brand_is_still_never_dropped(self, conn):
        assert "Never drop a brand or qualifier" in _prompt(conn)

    def test_nutrition_is_still_never_invented_here(self, conn):
        assert "NEVER estimate or invent calories/protein" in _prompt(conn)
