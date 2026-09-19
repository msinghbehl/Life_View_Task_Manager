"""Food table and resolution logic (ticket 34)."""
from __future__ import annotations

from datetime import date
from fractions import Fraction

import pytest

from core.food import (
    create_food,
    delete_food,
    edit_food,
    get_food,
    list_live_foods,
    lookup_by_name_or_alias,
    resolve_food_to_entries,
)
from core.units import Unit
from core.sources import Source


@pytest.fixture
def food_fixture(conn):
    """Create seed foods: eggs (140 cal, 12g protein per egg) and banana (105 cal, 1.2g protein)."""
    egg_id = create_food(
        conn,
        name="Egg",
        portion="1 large",
        calories=140,
        protein_mg=12000,  # 12g = 12000mg
        aliases="eggs",
    )
    banana_id = create_food(
        conn,
        name="Banana",
        portion="1 medium",
        calories=105,
        protein_mg=1200,  # 1.2g = 1200mg
        aliases="plantain",
    )
    return {"egg": egg_id, "banana": banana_id}


class TestCreateFood:
    def test_creates_a_food_row(self, conn):
        food_id = create_food(
            conn,
            name="Chicken Breast",
            portion="100g cooked",
            calories=165,
            protein_mg=31000,  # 31g = 31000mg
        )
        assert food_id > 0
        row = get_food(conn, food_id)
        assert row["name"] == "Chicken Breast"
        assert row["portion"] == "100g cooked"
        assert row["calories"] == 165
        assert row["protein_mg"] == 31000
        assert row["deleted_at"] is None

    def test_creates_with_aliases(self, conn):
        food_id = create_food(
            conn,
            name="Greek Yogurt",
            portion="1 cup",
            calories=150,
            protein_mg=20000,
            aliases="yogurt, plain, greek",
        )
        row = get_food(conn, food_id)
        # Aliases are normalized to lowercase, comma-separated (no leading/trailing spaces)
        assert row["aliases"] == "yogurt,plain,greek"

    def test_rejects_empty_name(self, conn):
        with pytest.raises(ValueError, match="food name must not be empty"):
            create_food(
                conn,
                name="   ",
                portion="1 serving",
                calories=100,
                protein_mg=5000,
            )

    def test_rejects_empty_portion(self, conn):
        with pytest.raises(ValueError, match="portion description must not be empty"):
            create_food(
                conn,
                name="Food",
                portion="   ",
                calories=100,
                protein_mg=5000,
            )

    def test_rejects_negative_calories(self, conn):
        with pytest.raises(ValueError, match="calories must not be negative"):
            create_food(
                conn,
                name="Food",
                portion="1 serving",
                calories=-100,
                protein_mg=5000,
            )

    def test_rejects_negative_protein_mg(self, conn):
        with pytest.raises(ValueError, match="protein_mg must not be negative"):
            create_food(
                conn,
                name="Food",
                portion="1 serving",
                calories=100,
                protein_mg=-1,
            )


class TestLookupByNameOrAlias:
    def test_finds_by_exact_name(self, conn, food_fixture):
        row = lookup_by_name_or_alias(conn, "Egg")
        assert row is not None
        assert row["id"] == food_fixture["egg"]

    def test_finds_by_name_case_insensitive(self, conn, food_fixture):
        row = lookup_by_name_or_alias(conn, "egg")
        assert row is not None
        assert row["id"] == food_fixture["egg"]

    def test_finds_by_alias(self, conn, food_fixture):
        row = lookup_by_name_or_alias(conn, "eggs")
        assert row is not None
        assert row["id"] == food_fixture["egg"]

    def test_finds_by_alias_case_insensitive(self, conn, food_fixture):
        row = lookup_by_name_or_alias(conn, "EGGS")
        assert row is not None
        assert row["id"] == food_fixture["egg"]

    def test_returns_none_for_unknown_food(self, conn):
        row = lookup_by_name_or_alias(conn, "unknown_food")
        assert row is None

    def test_returns_none_for_empty_query(self, conn):
        row = lookup_by_name_or_alias(conn, "   ")
        assert row is None

    def test_soft_deleted_food_is_not_found(self, conn, food_fixture):
        delete_food(conn, food_fixture["egg"])
        row = lookup_by_name_or_alias(conn, "egg")
        assert row is None


class TestListLiveFoods:
    def test_lists_only_live_foods(self, conn, food_fixture):
        live_foods = list_live_foods(conn)
        assert len(live_foods) == 2
        assert {row["id"] for row in live_foods} == {food_fixture["egg"], food_fixture["banana"]}

    def test_excludes_soft_deleted(self, conn, food_fixture):
        delete_food(conn, food_fixture["egg"])
        live_foods = list_live_foods(conn)
        assert len(live_foods) == 1
        assert live_foods[0]["id"] == food_fixture["banana"]


class TestEditFood:
    def test_edits_calories(self, conn, food_fixture):
        edit_food(conn, food_fixture["egg"], calories=150)
        row = get_food(conn, food_fixture["egg"])
        assert row["calories"] == 150
        assert row["protein_mg"] == 12000  # unchanged

    def test_edits_protein_mg(self, conn, food_fixture):
        edit_food(conn, food_fixture["egg"], protein_mg=13000)
        row = get_food(conn, food_fixture["egg"])
        assert row["protein_mg"] == 13000
        assert row["calories"] == 140  # unchanged

    def test_edits_portion(self, conn, food_fixture):
        edit_food(conn, food_fixture["egg"], portion="2 large")
        row = get_food(conn, food_fixture["egg"])
        assert row["portion"] == "2 large"

    def test_edit_rejects_negative_calories(self, conn, food_fixture):
        with pytest.raises(ValueError, match="calories must not be negative"):
            edit_food(conn, food_fixture["egg"], calories=-1)

    def test_edit_rejects_empty_portion(self, conn, food_fixture):
        with pytest.raises(ValueError, match="portion description must not be empty"):
            edit_food(conn, food_fixture["egg"], portion="   ")

    def test_edit_rejects_soft_deleted_food(self, conn, food_fixture):
        delete_food(conn, food_fixture["egg"])
        with pytest.raises(ValueError, match="soft-deleted"):
            edit_food(conn, food_fixture["egg"], calories=150)


class TestDeleteFood:
    def test_soft_deletes_food(self, conn, food_fixture):
        delete_food(conn, food_fixture["egg"])
        row = get_food(conn, food_fixture["egg"])
        assert row["deleted_at"] is not None

    def test_soft_deleted_food_is_not_in_live_list(self, conn, food_fixture):
        delete_food(conn, food_fixture["egg"])
        live = list_live_foods(conn)
        assert len(live) == 1
        assert live[0]["id"] == food_fixture["banana"]

    def test_rejects_double_delete(self, conn, food_fixture):
        delete_food(conn, food_fixture["egg"])
        with pytest.raises(ValueError, match="already deleted"):
            delete_food(conn, food_fixture["egg"])

    def test_rejects_unknown_food_id(self, conn):
        with pytest.raises(ValueError, match="does not exist"):
            delete_food(conn, 9999)


# D3: Round-once logic for food resolution
class TestResolveFoodToEntries:
    def test_resolves_one_egg_to_140_cal_and_12g_protein(self, conn, food_fixture):
        result = resolve_food_to_entries(conn, food_fixture["egg"], 1)
        assert result == (140, 12), "1 egg should resolve to 140 cal and 12g protein"

    def test_resolves_two_eggs_to_280_cal_and_24g_protein(self, conn, food_fixture):
        result = resolve_food_to_entries(conn, food_fixture["egg"], 2)
        assert result == (280, 24), "2 eggs should resolve to 280 cal and 24g protein"

    def test_resolves_three_bananas_to_4g_protein_not_3(self, conn, food_fixture):
        """D3's critical test: three bananas should log 4g protein, not 3.

        Per banana: 1200 mg = 1.2g
        Three bananas: 3600 mg = 3.6g
        Rounded once: 4g (not 3g)

        Without Fraction: round(1.2) = 1, 3*1 = 3 (WRONG)
        With Fraction: 3 * Fraction(1200, 1000) = Fraction(3600, 1000) = 3.6, round = 4 (CORRECT)
        """
        result = resolve_food_to_entries(conn, food_fixture["banana"], 3)
        assert result == (315, 4), f"3 bananas should resolve to 315 cal and 4g protein, got {result}"

    def test_resolves_two_bananas_to_210_cal_and_2g_protein(self, conn, food_fixture):
        """Two bananas: 2400 mg = 2.4g, rounded = 2g."""
        result = resolve_food_to_entries(conn, food_fixture["banana"], 2)
        assert result == (210, 2), f"2 bananas should resolve to 210 cal and 2g protein, got {result}"

    def test_resolves_half_banana(self, conn, food_fixture):
        """Half banana: 52.5 cal, 600 mg = 0.6g. Half-up (D3's amendment,
        not banker's rounding): both ties round UP -> 53 cal, 1g protein."""
        result = resolve_food_to_entries(conn, food_fixture["banana"], Fraction(1, 2))
        # 0.5 * 105 = 52.5 -> 53 (half-up, NOT banker's rounding's 52)
        # 0.5 * 1200 = 600 mg = 0.6g -> 1g (not a tie either way)
        assert result == (53, 1), f"Half banana should resolve to 53 cal and 1g protein, got {result}"

    def test_resolves_unknown_food_returns_none(self, conn):
        result = resolve_food_to_entries(conn, 9999, 1)
        assert result is None

    def test_resolves_soft_deleted_food_returns_none(self, conn, food_fixture):
        delete_food(conn, food_fixture["egg"])
        result = resolve_food_to_entries(conn, food_fixture["egg"], 1)
        assert result is None


class TestMultiUnitResolution:
    """D2: One food yields up to two Entries, one per unit (Calories and Grams)."""

    def test_resolves_eggs_to_two_amounts(self, conn, food_fixture):
        """One egg should yield 140 calories and 12g protein."""
        result = resolve_food_to_entries(conn, food_fixture["egg"], 1)
        assert result == (140, 12)
        # Returns both amounts; caller filters by live Allowances

    def test_two_eggs_yields_280_cal_24g_protein(self, conn, food_fixture):
        """Two eggs: 280 calories and 24g protein."""
        result = resolve_food_to_entries(conn, food_fixture["egg"], 2)
        assert result == (280, 24)


class TestFoodVsEntries:
    """D1: Correcting a food row leaves existing Entries untouched."""

    def test_entry_table_has_no_food_id_column(self, conn):
        """The assertion that actually carries D1: `entry` has NO `food_id`
        column at all. With no reference to dereference, "correcting a food
        row cannot rewrite past Entries" is structural, not merely
        observed -- a test that only edits a food and re-reads an unrelated
        Entry (the one below) would keep passing even after someone added
        the column and a dereference; this one fails the moment the column
        exists."""
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(entry)").fetchall()}
        assert "food_id" not in columns, (
            "entry must never gain a food_id column (D1) -- the Entry stores "
            "the resolved amount, never a reference the fold would dereference"
        )

    def test_correcting_food_does_not_affect_past_entries(self, conn, food_fixture):
        from core.allowances import create_allowance, Direction, AllowancePeriod
        from core.areas import list_live_areas
        from core.entries import create_entry

        # Get a real area (not Unsorted)
        areas = [a for a in list_live_areas(conn) if not a["is_unsorted"]]
        assert len(areas) > 0, "No non-Unsorted areas found for test"
        area_id = areas[0]["id"]

        # Create a calories allowance
        cal_allowance = create_allowance(
            conn,
            area_id,
            "Daily Calories",
            Direction.CAP,
            AllowancePeriod.DAY,
            Unit.CALORIES,
            2500,
            date(2026, 9, 1),
        )

        # Create an entry using the egg's original values (140 cal per egg, 2 eggs = 280 cal)
        entry_id = create_entry(
            conn,
            280,
            Unit.CALORIES,
            date(2026, 9, 1),
            (cal_allowance,),
            date(2026, 9, 1),
            note="2 eggs", source=Source.SCRIPT,
        )

        # Get the entry value before food correction
        entry_before = conn.execute("SELECT amount FROM entry WHERE id = ?", (entry_id,)).fetchone()
        assert entry_before["amount"] == 280

        # Now correct the food (change egg from 140 cal to 150 cal)
        edit_food(conn, food_fixture["egg"], calories=150)

        # The entry should still have the original amount (280 cal)
        entry_after = conn.execute("SELECT amount FROM entry WHERE id = ?", (entry_id,)).fetchone()
        assert entry_after["amount"] == 280, "Entry amount should not change when food is corrected"

    # D2's "only one unit tracked, skip the other silently" is proven
    # through the real caller (bot_ops.execute_food), not by inspecting
    # resolve_food_to_entries's return value -- see
    # tests/test_food_capture.py::TestPartialResolution.
