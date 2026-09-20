"""A size word attached to the UNIT is kept (ticket 95).

> *"3 small to medium sized slices of chili chicken bread toast"*

classified as `'chili chicken bread toast' x3` — "small to medium sized"
dropped — so the lookup assumed a large slice with 80 g of chicken and
priced it at 320 cal each.

⚠️ Ticket 81 already required size words to be kept, and it was not
enough. Its examples all put the size on the **food** ("small cookie",
"large latte"), while here the size sits on the **unit** ("small
*slices*") — and there the model reads it as packaging and discards it.
Reproduced 2/2 on a food with no matching row, so it was the rule and not
a poisoned table.

⚠️ Ticket 93's rule did not reach it either: that one is about a stated
*measurement* ("8oz", "50g per piece"), and "small to medium" is a
judgement, not a number.
"""
from __future__ import annotations

from datetime import date

import pytest

from bot_ops.classifier_prompt import build_prompt, load_context

TODAY = date(2026, 9, 20)


def _prompt(conn) -> str:
    return build_prompt(load_context(conn), "anything", TODAY)


class TestTheRuleIsStated:
    def test_a_size_on_the_unit_must_be_carried(self, conn):
        assert "A size word attached to the UNIT counts too" in _prompt(conn)

    def test_it_names_why_the_word_gets_lost(self, conn):
        """The reason is the useful half: it is dropped *because* it reads
        like packaging, not because size is thought unimportant."""
        assert "it reads like packaging" in _prompt(conn)

    def test_the_worked_example_is_the_real_failure(self, conn):
        p = _prompt(conn)
        assert "small to medium sized slices of chili chicken bread toast" in p
        assert "assume a large slice with 80g of" in p

    @pytest.mark.parametrize("unit", ["slices", "pieces", "bowl"])
    def test_several_unit_words_are_covered(self, conn, unit):
        """One example would make the rule look like it was about slices
        specifically."""
        assert unit in _prompt(conn)


class TestTheEarlierRulesStillStand:
    """⚠️ Five qualifier rules now sit in one block. A prompt edit is
    exactly where an older instruction gets silently clipped — ticket 93
    added this guard for four of them; this is the fifth."""

    def test_size_on_the_food_is_still_kept(self, conn):
        assert "Size and style words are qualifiers too" in _prompt(conn)

    def test_a_stated_measurement_is_still_carried(self, conn):
        assert "stated MEASUREMENT is the strongest qualifier" in _prompt(conn)

    def test_inventing_a_qualifier_is_still_forbidden(self, conn):
        assert "Never invent a qualifier that was not said" in _prompt(conn)

    def test_a_compound_dish_is_still_one_food(self, conn):
        assert "A compound dish name is ONE food" in _prompt(conn)

    def test_a_brand_is_still_never_dropped(self, conn):
        assert "Never drop a brand or qualifier" in _prompt(conn)
