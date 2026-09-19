"""A food's portion describes ONE serving, never several (ticket 91).

> *"I sent a command for egg whites 5 in Telegram and I think it
> multiplied it by 5 twice."*

It did:

    food  'Egg Whites'   portion "5"    125 cal · 25 g   (the figures for FIVE)
    entry 5 x Egg Whites                625 cal · 125 g  (five logged as twenty-five)

⚠️ **This is the row ticket 81's own audit looked straight at and waved
through.** That audit asked *"does the portion lead with a number other
than 1?"*, found five hits, and excused every one as a mass or volume —
`240 ml`, `150 g`, `114 g`, `86 g` and, wrongly, `5`.

The distinction it missed: a mass or volume **is** one serving ("one
240 ml serving"), while a bare number is a **count of servings**. Ticket
81's fix also only ran at *lookup* time, so it could never have reached a
row that predated it.
"""
from __future__ import annotations

from datetime import date
from fractions import Fraction

import pytest

from core.food import create_food, edit_food, resolve_food_to_entries

TODAY = date(2026, 9, 19)


class TestTheGuard:
    def test_a_bare_count_portion_is_refused(self, conn):
        with pytest.raises(ValueError, match="bare count"):
            create_food(conn, "Egg Whites", "5", 125, 25_000)

    def test_the_message_says_what_to_write_instead(self, conn):
        """A refusal that does not teach is just a wall."""
        with pytest.raises(ValueError) as exc:
            create_food(conn, "Egg Whites", "5", 125, 25_000)
        assert "multiplied twice" in str(exc.value)
        assert "one unit" in str(exc.value)

    def test_a_decimal_bare_count_is_refused_too(self, conn):
        with pytest.raises(ValueError, match="bare count"):
            create_food(conn, "Thing", "2.5", 100, 1_000)

    @pytest.mark.parametrize(
        "portion",
        ["240 ml", "150 g", "114 g", "86 g", "1 slice", "1 medium banana (118g)",
         "5 egg whites (165g)", "0.75 of a restaurant serving"],
    )
    def test_every_legitimate_portion_survives(self, conn, portion):
        """⚠️ The over-correction guard, and the reason the rule is
        narrow. A mass or volume IS one serving; `5 egg whites (165g)` is
        a named serving of five, which the quantity then multiplies
        honestly. Rejecting those would empty the food table."""
        assert create_food(conn, f"Food {portion}", portion, 100, 1_000) > 0

    def test_editing_a_portion_is_guarded_too(self, conn):
        """⚠️ The table is written from three places — the classifier's
        lookup, `scripts/foods.py`, and a CSV import — so a guard on one
        guards nothing. It lives in `core`, which all three go through."""
        fid = create_food(conn, "Egg Whites", "1 egg white", 25, 5_000)
        with pytest.raises(ValueError, match="bare count"):
            edit_food(conn, fid, portion="5")


class TestTheArithmeticItProtects:
    def test_one_unit_scales_honestly(self, conn):
        fid = create_food(conn, "Egg Whites", "1 egg white", 25, 5_000)
        cals, protein = resolve_food_to_entries(conn, fid, Fraction(5))
        assert (cals, protein) == (125, 25)

    def test_the_old_row_would_have_quintupled_it(self, conn):
        """⚠️ Pins the size of the bug, not just its presence. Written by
        hand because the guard now refuses to create such a row at all —
        which is the point."""
        conn.execute(
            "INSERT INTO food (name, portion, calories, protein_mg) VALUES (?, ?, ?, ?)",
            ("Egg Whites", "5", 125, 25_000),
        )
        fid = conn.execute("SELECT id FROM food WHERE name = 'Egg Whites'").fetchone()["id"]
        cals, _ = resolve_food_to_entries(conn, fid, Fraction(5))
        assert cals == 625  # five whites logged as twenty-five


class TestTheAuditRuleThatMissedIt:
    """⚠️ The rule ticket 81 *should* have used, asserted directly so the
    same misclassification cannot be made again by hand."""

    @pytest.mark.parametrize("portion", ["5", "3", "12", "2.5"])
    def test_a_bare_number_is_a_count(self, conn, portion):
        from core.food import _BARE_COUNT_PORTION

        assert _BARE_COUNT_PORTION.match(portion) is not None

    @pytest.mark.parametrize("portion", ["240 ml", "86 g", "5 egg whites", "1 slice"])
    def test_a_number_with_a_unit_is_a_serving(self, conn, portion):
        from core.food import _BARE_COUNT_PORTION

        assert _BARE_COUNT_PORTION.match(portion) is None
