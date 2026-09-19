"""The nutrition view's grouping (ticket 62).

⚠️ Parsing lives in `core.entries.nutrition_logged_on`, not the client,
because the food's name survives only in the Entry's note -- ticket 34 D1
deliberately refused a `food_id` column on `entry` -- and a note format
parsed in two places drifts.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.allowances import AllowancePeriod, Direction, create_allowance
from core.entries import create_entry, nutrition_logged_on
from core.units import Unit
from core.sources import Source

DAY = date(2026, 9, 8)


def _allowances(conn: sqlite3.Connection) -> tuple[int, int]:
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    cal = create_allowance(
        conn, area, "Calories", Direction.CAP, AllowancePeriod.DAY, Unit.CALORIES, 2500, DAY
    )
    pro = create_allowance(
        conn, area, "Protein", Direction.FLOOR, AllowancePeriod.DAY, Unit.GRAMS, 150, DAY
    )
    return cal, pro


def _eat(conn, cal_id, pro_id, note, calories, protein):
    create_entry(conn, calories, Unit.CALORIES, DAY, [cal_id], DAY, note=note, source=Source.SCRIPT)
    create_entry(conn, protein, Unit.GRAMS, DAY, [pro_id], DAY, note=note, source=Source.SCRIPT)


class TestNutritionGrouping:
    def test_the_same_food_twice_is_one_row_with_a_quantity(self, conn):
        """The reported ask. Two bananas are one row reading 2x, not two
        rows to add up by eye."""
        cal, pro = _allowances(conn)
        _eat(conn, cal, pro, "1 x Banana", 121, 1)
        _eat(conn, cal, pro, "1 x Banana", 121, 1)

        rows = nutrition_logged_on(conn, DAY)
        assert len(rows) == 1
        assert rows[0] == {"food": "Banana", "quantity": 2.0, "calories": 242, "protein_g": 2}

    def test_only_food_entries_appear(self, conn):
        """⚠️ The whole point of the rewrite. Fluids, coffee counts and
        toothbrushings are real Entries and must NOT be here -- listing
        everything made the view too noisy to check against what you
        remember eating."""
        cal, pro = _allowances(conn)
        area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
        fluids = create_allowance(
            conn, area, "Fluids", Direction.FLOOR, AllowancePeriod.DAY,
            Unit.FLUID_OUNCES, 100, DAY,
        )
        _eat(conn, cal, pro, "1 x Banana", 121, 1)
        create_entry(conn, 22, Unit.FLUID_OUNCES, DAY, [fluids], DAY, source=Source.SCRIPT)
        # ⚠️ This one carries a FOOD-SHAPED note on a non-nutrition unit.
        # Without it the test passed with the unit filter removed
        # entirely, because the note pattern alone rejected every other
        # non-food row -- the filter under test was doing no work.
        create_entry(conn, 12, Unit.FLUID_OUNCES, DAY, [fluids], DAY, note="1 x Water", source=Source.SCRIPT)

        rows = nutrition_logged_on(conn, DAY)
        assert [r["food"] for r in rows] == ["Banana"], "a drink is not nutrition"
        assert all(r["food"] != "Water" for r in rows)

    def test_a_note_that_is_not_a_food_capture_is_skipped(self, conn):
        """A hand-written note on a calorie Entry is not "1 x <food>" and
        cannot be attributed to a food, so it is left out rather than
        guessed at."""
        cal, pro = _allowances(conn)
        create_entry(conn, 300, Unit.CALORIES, DAY, [cal], DAY, note="lunch out, guessed", source=Source.SCRIPT)
        assert nutrition_logged_on(conn, DAY) == []

    def test_quantity_counts_once_per_capture_not_once_per_unit(self, conn):
        """⚠️ A food writes TWO Entries with the same note (34 D2). Adding
        the quantity on both would report every food at double the amount
        actually eaten."""
        cal, pro = _allowances(conn)
        _eat(conn, cal, pro, "2 x Egg", 140, 12)
        assert nutrition_logged_on(conn, DAY)[0]["quantity"] == 2.0

    def test_a_voided_entry_disappears(self, conn):
        """The view reads `entry_live`, so correcting a mis-resolved food
        by voiding it actually removes it here."""
        from core.entries import void_entry

        cal, pro = _allowances(conn)
        create_entry(conn, 110, Unit.CALORIES, DAY, [cal], DAY, note="1 x Wrong Chicken", source=Source.SCRIPT)
        entry_id = conn.execute("SELECT MAX(id) m FROM entry").fetchone()["m"]
        void_entry(conn, entry_id, DAY)
        assert nutrition_logged_on(conn, DAY) == []

    def test_a_half_portion_keeps_its_fraction(self, conn):
        cal, pro = _allowances(conn)
        _eat(conn, cal, pro, "0.5 x Bread", 60, 2)
        assert nutrition_logged_on(conn, DAY)[0]["quantity"] == 0.5
