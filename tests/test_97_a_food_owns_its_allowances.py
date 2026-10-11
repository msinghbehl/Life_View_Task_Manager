"""A food declares which Allowances it counts against (ticket 97).

> *"When I added the egg whites earlier it also for some reason picked up
> brushing and changed its count, also when I add coffee it doesn't
> sometimes pick up coffee log for the allowances of no more than 3
> coffee."*

Two reports, one defect. A food row carried nutrition and nothing else,
so whether a food ALSO counts against a COUNT Allowance was decided by
the classifier, per message. Measured against the live database, four
trials each:

    "5 egg whites"               -> invented ENTRY 5 COUNT -> Teeth  2/4
    "office coffee"              -> omitted  ENTRY 1 COUNT -> Caffeine    4/4
    "had a coffee at the office" -> omitted  ENTRY 1 COUNT -> Caffeine    3/4

`Caffeine` and `Teeth` are both COUNT/day, so -- unlike CALORIES, which
`write_food_entries` resolves from the unit alone -- nothing about the
number 5 says which Allowance it belongs to. With no fact to read, the
model guessed, in both directions.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from fractions import Fraction

import pytest

from bot_ops.execute_food_writes import write_food_entries
from bot_ops.food_entry_guard import partition_echoed_entries
from bot_ops.operations import EntryOperation, FoodOperation
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.food import create_food
from core.food_allowances import (
    allowance_units_for_food,
    link_food_to_allowance,
    links_for_food,
    unlink_food_from_allowance,
)
from core.units import Unit

TODAY = date(2026, 9, 20)


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Personal'").fetchone()["id"]


@pytest.fixture
def coffee_cap(conn: sqlite3.Connection) -> int:
    return create_allowance(
        conn, _area(conn), "Caffeine", Direction.CAP, AllowancePeriod.DAY,
        Unit.COUNT, 3, date(2026, 9, 1),
    )


@pytest.fixture
def brushing_floor(conn: sqlite3.Connection) -> int:
    return create_allowance(
        conn, _area(conn), "Teeth", Direction.FLOOR, AllowancePeriod.DAY,
        Unit.COUNT, 2, date(2026, 9, 1),
    )


@pytest.fixture
def coffee_food(conn: sqlite3.Connection) -> int:
    return create_food(conn, "Workplace coffee", "1 x 12 oz cup", 100, 2500)


@pytest.fixture
def egg_whites(conn: sqlite3.Connection) -> int:
    return create_food(conn, "Egg white", "1 egg white (33g)", 25, 5000)


def _count_entries(conn: sqlite3.Connection, allowance_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT e.id, e.amount FROM entry e
        JOIN entry_allowance ea ON ea.entry_id = e.id
        WHERE ea.allowance_id = ? AND e.voided_at IS NULL
        ORDER BY e.id
        """,
        (allowance_id,),
    ).fetchall()


class TestTheOmission:
    """The `Caffeine` half — 4 of 4 trials dropped it."""

    def test_a_linked_food_writes_its_count(self, conn, coffee_cap, coffee_food):
        link_food_to_allowance(conn, coffee_food, coffee_cap, 1)
        write_food_entries(conn, "Workplace coffee", "1", 100, 3, TODAY, TODAY, food_id=coffee_food)
        rows = _count_entries(conn, coffee_cap)
        assert [r["amount"] for r in rows] == [1]

    def test_the_count_scales_with_quantity(self, conn, coffee_cap, coffee_food):
        """Three coffees is three against the cap, not one."""
        link_food_to_allowance(conn, coffee_food, coffee_cap, 1)
        write_food_entries(conn, "Workplace coffee", "3", 300, 8, TODAY, TODAY, food_id=coffee_food)
        assert [r["amount"] for r in _count_entries(conn, coffee_cap)] == [3]

    def test_an_unlinked_food_writes_no_count(self, conn, coffee_cap, egg_whites):
        """⚠️ The other direction, and the reason this is a LINK rather
        than a sweep over every COUNT Allowance: egg whites must not
        touch the coffee cap just because both speak COUNT."""
        write_food_entries(conn, "Egg white", "5", 125, 25, TODAY, TODAY, food_id=egg_whites)
        assert _count_entries(conn, coffee_cap) == []

    def test_omitting_food_id_writes_no_count(self, conn, coffee_cap, coffee_food):
        """Pins the fallback explicitly: a caller that forgets `food_id`
        silently skips every link, which is the omission this ticket
        closes — so it must be visible in a test, not discovered later."""
        link_food_to_allowance(conn, coffee_cap and coffee_food, coffee_cap, 1)
        write_food_entries(conn, "Workplace coffee", "1", 100, 3, TODAY, TODAY)
        assert _count_entries(conn, coffee_cap) == []


class TestTheInvention:
    """The `Teeth` half — 2 of 4 trials invented it."""

    def test_an_echoed_count_against_an_unlinked_allowance_is_refused(
        self, conn, brushing_floor, egg_whites
    ):
        """The exact reproduced operation pair, verbatim."""
        ops = [
            FoodOperation(food_name="Egg white", quantity="5", occurred_on="2026-09-20"),
            EntryOperation(
                amount=5, unit="COUNT", occurred_on="2026-09-20",
                allowance_ids=(brushing_floor,), candidate_names=(), note=None,
            ),
        ]
        kept, questions = partition_echoed_entries(conn, ops)
        assert [type(o).__name__ for o in kept] == ["FoodOperation"]
        assert len(questions) == 1
        assert "Teeth" in questions[0].text

    def test_it_is_a_question_not_a_silent_drop(self, conn, brushing_floor, egg_whites):
        """⚠️ Load-bearing. Silently deleting the operation would trade a
        wrong write for a wrong omission, and nothing would announce it.
        CLAUDE.md: a refusal teaches, a false success asserts."""
        ops = [
            FoodOperation(food_name="Egg white", quantity="5", occurred_on="2026-09-20"),
            EntryOperation(
                amount=5, unit="COUNT", occurred_on="2026-09-20",
                allowance_ids=(brushing_floor,), candidate_names=(), note=None,
            ),
        ]
        _, questions = partition_echoed_entries(conn, ops)
        assert questions, "an unlinked echo must reach the user as words"

    def test_a_linked_echo_is_dropped_silently(self, conn, coffee_cap, coffee_food):
        """⚠️ The opposite ruling for the opposite case. Here the link
        already writes the Entry, so the model's copy is a duplicate that
        would double-count — and there is nothing to ask about."""
        link_food_to_allowance(conn, coffee_food, coffee_cap, 1)
        ops = [
            FoodOperation(food_name="Workplace coffee", quantity="1", occurred_on="2026-09-20"),
            EntryOperation(
                amount=1, unit="COUNT", occurred_on="2026-09-20",
                allowance_ids=(coffee_cap,), candidate_names=(), note=None,
            ),
        ]
        kept, questions = partition_echoed_entries(conn, ops)
        assert [type(o).__name__ for o in kept] == ["FoodOperation"]
        assert questions == []


class TestWhatMustSurvive:
    """⚠️ The over-correction is the worse bug. A guard that ate every
    COUNT Entry near a food would silence honest logging."""

    def test_a_different_amount_is_left_alone(self, conn, brushing_floor, egg_whites):
        """"5 egg whites and I brushed twice" — 2 is its own fact."""
        ops = [
            FoodOperation(food_name="Egg white", quantity="5", occurred_on="2026-09-20"),
            EntryOperation(
                amount=2, unit="COUNT", occurred_on="2026-09-20",
                allowance_ids=(brushing_floor,), candidate_names=(), note=None,
            ),
        ]
        kept, questions = partition_echoed_entries(conn, ops)
        assert len(kept) == 2 and questions == []

    def test_an_entry_with_a_note_is_left_alone(self, conn, brushing_floor, egg_whites):
        ops = [
            FoodOperation(food_name="Egg white", quantity="5", occurred_on="2026-09-20"),
            EntryOperation(
                amount=5, unit="COUNT", occurred_on="2026-09-20",
                allowance_ids=(brushing_floor,), candidate_names=(), note="brushed",
            ),
        ]
        kept, _ = partition_echoed_entries(conn, ops)
        assert len(kept) == 2

    def test_a_batch_with_no_food_is_untouched(self, conn, brushing_floor):
        ops = [
            EntryOperation(
                amount=5, unit="COUNT", occurred_on="2026-09-20",
                allowance_ids=(brushing_floor,), candidate_names=(), note=None,
            ),
        ]
        kept, questions = partition_echoed_entries(conn, ops)
        assert len(kept) == 1 and questions == []

    def test_an_unresolved_entry_still_reaches_the_asker(self, conn, egg_whites):
        """An Entry with no allowance_ids is `_execute_entry`'s job to
        ask about — this guard must not swallow it first."""
        ops = [
            FoodOperation(food_name="Egg white", quantity="5", occurred_on="2026-09-20"),
            EntryOperation(
                amount=5, unit="COUNT", occurred_on="2026-09-20",
                allowance_ids=(), candidate_names=("Teeth",), note=None,
            ),
        ]
        kept, questions = partition_echoed_entries(conn, ops)
        assert len(kept) == 2 and questions == []


class TestTheLinkItself:
    def test_an_automatic_unit_is_refused(self, conn, coffee_food):
        """⚠️ CALORIES is already resolved from the unit, so a link would
        write the amount twice."""
        cal = create_allowance(
            conn, _area(conn), "Calories", Direction.CAP, AllowancePeriod.DAY,
            Unit.CALORIES, 2500, date(2026, 9, 1),
        )
        with pytest.raises(ValueError, match="already writes automatically"):
            link_food_to_allowance(conn, coffee_food, cal, 1)

    def test_relinking_updates_in_place(self, conn, coffee_cap, coffee_food):
        link_food_to_allowance(conn, coffee_food, coffee_cap, 1)
        link_food_to_allowance(conn, coffee_food, coffee_cap, 2)
        rows = links_for_food(conn, coffee_food)
        assert len(rows) == 1 and rows[0]["units_per_portion"] == 2

    def test_unlink_removes_it(self, conn, coffee_cap, coffee_food):
        link_food_to_allowance(conn, coffee_food, coffee_cap, 1)
        unlink_food_from_allowance(conn, coffee_food, coffee_cap)
        assert links_for_food(conn, coffee_food) == []

    def test_unlinking_nothing_is_refused_not_silently_ok(self, conn, coffee_cap, coffee_food):
        """CLAUDE.md: a write that changes nothing must never report success."""
        with pytest.raises(ValueError, match="nothing to unlink"):
            unlink_food_from_allowance(conn, coffee_food, coffee_cap)

    def test_a_fractional_quantity_rounds_half_up(self, conn, coffee_cap, coffee_food):
        """Mirrors `resolve_food_to_entries` exactly — half-up, never
        banker's rounding, so half a unit never folds to zero."""
        link_food_to_allowance(conn, coffee_food, coffee_cap, 1)
        resolved = allowance_units_for_food(conn, coffee_food, Fraction(1, 2))
        assert resolved == [(coffee_cap, Unit.COUNT, 1)]
