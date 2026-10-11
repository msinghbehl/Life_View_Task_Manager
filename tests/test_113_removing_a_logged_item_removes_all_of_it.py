"""Removing a logged item removes all of it (ticket 113).

> *"I had logged an extra office coffee but I couldn't remove it from the
> calories logged since it was clubbed ... we should have a way to remove
> the items in there and they should also clear from calories and protein
> too."*

One food capture writes two or three INDEPENDENT Entry rows — calories,
protein, and since ticket 97 one per linked COUNT Allowance. Nothing tied
them together; they shared a `note` and a `created_at` within ~50ms and
that was all. So the undo removed a **third** of the thing. Observed on
the live database, 2026-10-02:

    841  1 COUNT    -> Caffeine     VOIDED 23:17:36   (the user's undo)
    839  100 CAL    -> Calories   still live        (orphaned)
    840  3 GRAMS    -> Protein    still live        (orphaned)

The Caffeine cap read a correct 3 while 400 calories of coffee sat on a day
that had had 300. The same user had already hand-voided a Chobani
calories/protein pair 64 minutes apart — the workaround that proves it.
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from bot_ops.execute_food_writes import write_food_entries
from core.allowance_log import AllowancePeriod, Direction, remaining
from core.allowances import create_allowance
from core.entries import create_entry, void_entry
from core.food import create_food
from core.food_allowances import link_food_to_allowance
from core.sources import Source
from core.units import Unit

TODAY = date(2026, 10, 2)


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Personal'").fetchone()["id"]


@pytest.fixture
def calories(conn: sqlite3.Connection) -> int:
    return create_allowance(
        conn, _area(conn), "Calories", Direction.CAP, AllowancePeriod.DAY,
        Unit.CALORIES, 2500, date(2026, 9, 1),
    )


@pytest.fixture
def protein(conn: sqlite3.Connection) -> int:
    return create_allowance(
        conn, _area(conn), "Protein", Direction.FLOOR, AllowancePeriod.DAY,
        Unit.GRAMS, 150, date(2026, 9, 1),
    )


@pytest.fixture
def coffee_cap(conn: sqlite3.Connection) -> int:
    return create_allowance(
        conn, _area(conn), "Caffeine", Direction.CAP, AllowancePeriod.DAY,
        Unit.COUNT, 3, date(2026, 9, 1),
    )


@pytest.fixture
def office_coffee(conn: sqlite3.Connection, coffee_cap: int) -> int:
    food = create_food(conn, "Workplace coffee", "1 x 12 oz cup", 100, 2500)
    link_food_to_allowance(conn, food, coffee_cap, 1)
    return food


def _live(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) c FROM entry_live").fetchone()["c"]


class TestTheReportedBug:
    def test_voiding_any_part_removes_the_whole_log(
        self, conn, calories, protein, coffee_cap, office_coffee
    ):
        """⚠️ The bug in one assertion, from the COUNT row the user
        actually tapped."""
        receipts = write_food_entries(
            conn, "Workplace coffee", "1", 100, 3, TODAY, TODAY, food_id=office_coffee
        )
        assert len(receipts) == 3, "calories, protein and the linked count"
        count_entry = receipts[-1].entity_id

        void_entry(conn, count_entry, TODAY)

        assert remaining(conn, calories, TODAY) == 2500
        assert remaining(conn, protein, TODAY) == 150
        assert remaining(conn, coffee_cap, TODAY) == 3
        assert _live(conn) == 0

    def test_it_works_from_the_calories_row_too(
        self, conn, calories, protein, coffee_cap, office_coffee
    ):
        """Whichever row the drawer happened to show, the act is one act."""
        receipts = write_food_entries(
            conn, "Workplace coffee", "1", 100, 3, TODAY, TODAY, food_id=office_coffee
        )
        void_entry(conn, receipts[0].entity_id, TODAY)
        assert _live(conn) == 0

    def test_it_returns_what_it_actually_voided(
        self, conn, calories, protein, coffee_cap, office_coffee
    ):
        """⚠️ The UI needs this. Moving three gauges on one tap without
        saying so is the same surprise in the other direction."""
        receipts = write_food_entries(
            conn, "Workplace coffee", "1", 100, 3, TODAY, TODAY, food_id=office_coffee
        )
        voided = void_entry(conn, receipts[0].entity_id, TODAY)
        assert len(voided) == 3

    def test_the_route_reports_the_count(
        self, conn, calories, protein, coffee_cap, office_coffee, client_factory
    ):
        receipts = write_food_entries(
            conn, "Workplace coffee", "1", 100, 3, TODAY, TODAY, food_id=office_coffee
        )
        r = client_factory(today=TODAY).delete(f"/entries/{receipts[0].entity_id}")
        assert r.status_code == 200, r.text
        assert r.json()["count"] == 3


class TestOnlyThatLogGoes:
    """⚠️ The over-correction would be far worse than the bug."""

    def test_a_second_coffee_is_untouched(
        self, conn, calories, protein, coffee_cap, office_coffee
    ):
        first = write_food_entries(
            conn, "Workplace coffee", "1", 100, 3, TODAY, TODAY, food_id=office_coffee
        )
        write_food_entries(
            conn, "Workplace coffee", "1", 100, 3, TODAY, TODAY, food_id=office_coffee
        )
        void_entry(conn, first[0].entity_id, TODAY)
        assert remaining(conn, coffee_cap, TODAY) == 2
        assert remaining(conn, calories, TODAY) == 2400
        assert _live(conn) == 3

    def test_two_identical_logs_in_the_same_instant_stay_separate(
        self, conn, calories, protein, coffee_cap, office_coffee
    ):
        """⚠️ Precisely what a `(note, created_at)` heuristic would have
        got wrong, and the reason this is an explicit id instead."""
        a = write_food_entries(
            conn, "Workplace coffee", "1", 100, 3, TODAY, TODAY, food_id=office_coffee
        )
        b = write_food_entries(
            conn, "Workplace coffee", "1", 100, 3, TODAY, TODAY, food_id=office_coffee
        )
        groups = {
            conn.execute("SELECT log_group FROM entry WHERE id = ?", (r[0].entity_id,)).fetchone()[0]
            for r in (a, b)
        }
        assert len(groups) == 2, "identical notes, same second, different acts"


class TestTheNullTrap:
    """⚠️ Every pre-0034 Entry and every manual single-Allowance one
    carries `log_group IS NULL`. `log_group = NULL` matches nothing in
    SQL — but a rewrite to `IS` semantics would match them ALL and void
    the entire history on one tap."""

    def test_a_manual_entry_voids_alone(self, conn, calories):
        a = create_entry(conn, 100, Unit.CALORIES, TODAY, (calories,), TODAY, source=Source.WEB)
        b = create_entry(conn, 200, Unit.CALORIES, TODAY, (calories,), TODAY, source=Source.WEB)
        assert void_entry(conn, a, TODAY) == [a]
        assert _live(conn) == 1
        assert remaining(conn, calories, TODAY) == 2300
        assert b is not None

    def test_many_ungrouped_entries_do_not_void_together(self, conn, calories):
        ids = [
            create_entry(conn, 10, Unit.CALORIES, TODAY, (calories,), TODAY, source=Source.WEB)
            for _ in range(5)
        ]
        void_entry(conn, ids[2], TODAY)
        assert _live(conn) == 4

    def test_a_grouped_and_an_ungrouped_entry_never_mix(
        self, conn, calories, protein, coffee_cap, office_coffee
    ):
        manual = create_entry(
            conn, 500, Unit.CALORIES, TODAY, (calories,), TODAY, source=Source.WEB
        )
        logged = write_food_entries(
            conn, "Workplace coffee", "1", 100, 3, TODAY, TODAY, food_id=office_coffee
        )
        void_entry(conn, logged[0].entity_id, TODAY)
        assert remaining(conn, calories, TODAY) == 2000, "the manual 500 survives"


class TestVoidingTwiceIsStillRefused:
    def test_a_second_void_of_the_same_log_is_refused(
        self, conn, calories, protein, coffee_cap, office_coffee
    ):
        """CLAUDE.md: a write that changes nothing must never report
        success."""
        receipts = write_food_entries(
            conn, "Workplace coffee", "1", 100, 3, TODAY, TODAY, food_id=office_coffee
        )
        void_entry(conn, receipts[0].entity_id, TODAY)
        with pytest.raises(ValueError, match="no live entry"):
            void_entry(conn, receipts[1].entity_id, TODAY)
