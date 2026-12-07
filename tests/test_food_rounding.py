"""FIX 1 (ticket 34): `core.food.round_half_up` must round ties UP, never
Python's builtin `round()` (banker's rounding / half-to-even), which sends
`2.5 -> 2` and, worse, `0.5 -> 0` -- a food with half a gram of protein
would silently log as zero, and a recurring `x.5` would silently
under-count every single day.

Split out of `tests/test_food.py` purely to keep that file under this
project's ~300-line convention -- this is a cohesive slice (one bug, one
rounding mode) with no dependency on the CRUD/lookup tests living there.
"""
from __future__ import annotations

from fractions import Fraction

from core.food import create_food, resolve_food_to_entries, round_half_up


class TestRoundHalfUp:
    """Proven directly against `round_half_up` (unit-level), and again
    through `resolve_food_to_entries` (integration-level, below) so a
    reintroduced `round()` fails both.

    ⚠️ Mutation-verified: reverting `resolve_food_to_entries`'s
    `round_half_up(...)` calls back to `round(...)` makes
    `TestFoodWithHalfGramProtein`'s two tests below fail (500mg would
    resolve to 0g instead of 1g; 2500mg to 2g instead of 3g) -- confirmed
    by hand during this ticket, then restored to green."""

    def test_half_rounds_up_not_to_even(self):
        assert round_half_up(Fraction(1, 2)) == 1

    def test_five_halves_rounds_up_not_to_even(self):
        assert round_half_up(Fraction(5, 2)) == 3

    def test_non_tie_rounds_normally(self):
        assert round_half_up(Fraction(11, 10)) == 1  # 1.1 -> 1
        assert round_half_up(Fraction(19, 10)) == 2  # 1.9 -> 2

    def test_whole_number_unchanged(self):
        assert round_half_up(Fraction(4, 1)) == 4


class TestFoodWithHalfGramProtein:
    """D3's amendment, proven end-to-end through resolve_food_to_entries:
    a food with exactly 500mg or 2500mg of protein per unit must round to
    1g / 3g respectively (half-up), not the 0g / 2g Python's round()
    (banker's rounding) would silently produce."""

    def test_500_mg_protein_resolves_to_1_gram_not_zero(self, conn):
        food_id = create_food(
            conn, name="Protein Wafer", portion="1 wafer", calories=50, protein_mg=500
        )
        result = resolve_food_to_entries(conn, food_id, 1)
        assert result == (50, 1), f"500mg protein should round to 1g, not 0g, got {result}"

    def test_2500_mg_protein_resolves_to_3_grams_not_2(self, conn):
        food_id = create_food(
            conn, name="Protein Bar", portion="1 bar", calories=200, protein_mg=2500
        )
        result = resolve_food_to_entries(conn, food_id, 1)
        assert result == (200, 3), f"2500mg protein should round to 3g, not 2g, got {result}"
