"""An Allowance that has not started yet must never receive an Entry.

⚠️ Found by adversarial review, and it was LIVE. `has_started_by` was
added for the read widgets, where an unstarted Allowance raised out of
`resolve_as_of` and 500'd the page. The **write** side was left unguarded
and fails far worse:

`create_entry` commits, and only THEN does receipt-building call
`remaining()` -- which raises `no version in force`. `bot.py`'s poller
catches the exception, logs it, and advances the offset. So the row
survives, the user sees **absolutely nothing**, and a phantom Entry sits
counting against a bound that does not exist yet.

Reproduced against a real base system: twelve Allowances created on a
Saturday to start the following Monday, one meal logged on the Sunday
in between. Both the food path and the ordinary Entry path had the
identical defect.

⚠️ Filtering is on `occurred_on`, never `today`: a backfilled Entry
belongs to the day it happened, and an Allowance that had not started
then did not govern it.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from bot_ops.execute import execute_operations
from bot_ops.operations import EntryOperation, FoodOperation
from core.allowances import AllowancePeriod, Direction, create_allowance, started_by
from core.food import create_food
from core.units import Unit

SUNDAY = date(2026, 9, 6)
MONDAY = date(2026, 9, 7)


def _area_id(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


def _future_protein(conn: sqlite3.Connection) -> int:
    return create_allowance(
        conn, _area_id(conn), "Protein", Direction.FLOOR,
        AllowancePeriod.DAY, Unit.GRAMS, 150, MONDAY,
    )


def _started_calories(conn: sqlite3.Connection) -> int:
    return create_allowance(
        conn, _area_id(conn), "Calories", Direction.CAP,
        AllowancePeriod.DAY, Unit.CALORIES, 2500, date(2026, 9, 1),
    )


class TestStartedByFilter:
    def test_it_drops_an_unstarted_allowance_and_keeps_a_started_one(
        self, conn: sqlite3.Connection
    ):
        cal = _started_calories(conn)
        protein = _future_protein(conn)

        assert started_by(conn, [cal, protein], SUNDAY) == (cal,)
        assert started_by(conn, [cal, protein], MONDAY) == (cal, protein)


class TestFoodCapture:
    def test_logging_before_the_start_date_writes_no_phantom_protein_entry(
        self, conn: sqlite3.Connection
    ):
        _started_calories(conn)
        _future_protein(conn)
        create_food(conn, "Egg", "1 egg", 70, 6000)

        result = execute_operations(
            conn, [FoodOperation(food_name="egg", quantity="2", occurred_on="2026-09-06")], SUNDAY
        )

        units = [
            r["unit"] for r in conn.execute("SELECT unit FROM entry ORDER BY id").fetchall()
        ]
        assert units == ["CALORIES"], f"a GRAMS Entry was written against an unstarted Allowance: {units}"
        assert len(result.receipts) == 1

    def test_the_same_food_logs_both_units_once_the_start_date_arrives(
        self, conn: sqlite3.Connection
    ):
        """The filter must be "not yet", not "never"."""
        _started_calories(conn)
        _future_protein(conn)
        create_food(conn, "Egg", "1 egg", 70, 6000)

        execute_operations(
            conn, [FoodOperation(food_name="egg", quantity="2", occurred_on="2026-09-07")], MONDAY
        )

        units = [
            r["unit"] for r in conn.execute("SELECT unit FROM entry ORDER BY id").fetchall()
        ]
        assert units == ["CALORIES", "GRAMS"]


class TestOrdinaryEntryCapture:
    def test_an_entry_naming_only_an_unstarted_allowance_asks_instead_of_writing(
        self, conn: sqlite3.Connection
    ):
        protein = _future_protein(conn)

        result = execute_operations(
            conn,
            [EntryOperation(
                amount=30, unit="GRAMS", occurred_on="2026-09-06",
                allowance_ids=(protein,), candidate_names=("Protein",),
            )],
            SUNDAY,
        )

        assert conn.execute("SELECT COUNT(*) AS n FROM entry").fetchone()["n"] == 0
        assert len(result.questions) == 1
        assert "not started" in result.questions[0].text
        assert result.receipts == []
