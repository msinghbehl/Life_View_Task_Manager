"""Proves `core.period_outcomes.fold_period_outcomes` is genuinely
shared, not "a Habit feature Allowance borrows" -- the ticket's own
second named risk.

One shared parametrized test suite builds an equivalent closed-period
history two ways -- as a Habit (weekday-set, one scheduled day per
period) and as an Allowance (a daily Cap) -- and asserts both entities'
own `period_outcomes_for` reproduce the *same* raw sequence, which in
turn folds to the *same* streak/shield result as calling
`fold_period_outcomes` directly. If this module ever needs
Habit-specific or Allowance-specific assertions to pass, the shared fold
has quietly grown an owner.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from typing import Protocol

import pytest

from core.allowance_log import period_outcomes_for as allowance_period_outcomes_for
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.habit_log import log_completion
from core.habit_log import period_outcomes_for as habit_period_outcomes_for
from core.habits import ScheduleKind, create_habit
from core.period_outcomes import RawOutcome, fold_period_outcomes
from core.units import Unit
from core.sources import Source


def _area_id(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


class EntityBuilder(Protocol):
    """Builds a real, DB-backed entity whose closed-period history
    reproduces a given `RawOutcome` sequence one-to-one, one period per
    calendar day starting at `start`."""

    def build(
        self, conn: sqlite3.Connection, sequence: list[RawOutcome], start: date
    ) -> tuple[int, date]: ...

    def period_outcomes_for(
        self, conn: sqlite3.Connection, entity_id: int, as_of_date: date
    ) -> list[RawOutcome]: ...


class HabitBuilder:
    """Each day is its own period (a weekday-set Habit scheduled every
    day of the week); MET/FAILED are produced by logging or omitting a
    Completion, PAUSED by an interval covering that single day."""

    def build(
        self, conn: sqlite3.Connection, sequence: list[RawOutcome], start: date
    ) -> tuple[int, date]:
        from core.habit_log import add_pause

        habit_id = create_habit(
            conn, _area_id(conn), "Cross-entity Habit", ScheduleKind.WEEKDAY_SET,
            start, weekdays=set(range(7)),
        )
        as_of = start + timedelta(days=len(sequence))
        for offset, raw in enumerate(sequence):
            d = start + timedelta(days=offset)
            if raw is RawOutcome.MET:
                log_completion(conn, habit_id, d, today=as_of, source=Source.SCRIPT)
            elif raw is RawOutcome.PAUSED:
                add_pause(conn, habit_id, d, d, today=as_of, source=Source.SCRIPT)
            # FAILED: leave the day untouched.
        return habit_id, as_of

    def period_outcomes_for(
        self, conn: sqlite3.Connection, entity_id: int, as_of_date: date
    ) -> list[RawOutcome]:
        return habit_period_outcomes_for(conn, entity_id, as_of_date)


class AllowanceBuilder:
    """Each day is its own period (a daily Cap); MET/FAILED are produced
    by logging an Entry under/over the bound, PAUSED by an interval
    covering that single day."""

    BOUND = 100

    def build(
        self, conn: sqlite3.Connection, sequence: list[RawOutcome], start: date
    ) -> tuple[int, date]:
        from core.allowance_log import add_pause
        from core.entries import create_entry

        allowance_id = create_allowance(
            conn, _area_id(conn), "Cross-entity Allowance", Direction.CAP,
            AllowancePeriod.DAY, Unit.COUNT, self.BOUND, start,
        )
        as_of = start + timedelta(days=len(sequence))
        for offset, raw in enumerate(sequence):
            d = start + timedelta(days=offset)
            if raw is RawOutcome.MET:
                pass  # nothing consumed -- trivially under bound
            elif raw is RawOutcome.FAILED:
                create_entry(conn, self.BOUND + 1, Unit.COUNT, d, [allowance_id], today=as_of, source=Source.SCRIPT)
            elif raw is RawOutcome.PAUSED:
                # Over bound (would fail without the pause) *and*
                # paused -- proves "met wins, else paused" the same way
                # a Habit's un-logged-but-paused day does.
                create_entry(conn, self.BOUND + 1, Unit.COUNT, d, [allowance_id], today=as_of, source=Source.SCRIPT)
                add_pause(conn, allowance_id, d, d, today=as_of, source=Source.SCRIPT)
        return allowance_id, as_of

    def period_outcomes_for(
        self, conn: sqlite3.Connection, entity_id: int, as_of_date: date
    ) -> list[RawOutcome]:
        return allowance_period_outcomes_for(conn, entity_id, as_of_date)


BUILDERS: dict[str, EntityBuilder] = {
    "habit": HabitBuilder(),
    "allowance": AllowanceBuilder(),
}

# Sequences deliberately exercise: a plain streak, a real reset, a
# shield earned and spent (holding the streak), two shields exhausted
# back to back, and a pause holding the streak unchanged.
SEQUENCES: list[list[RawOutcome]] = [
    [RawOutcome.MET] * 5,
    [RawOutcome.MET, RawOutcome.MET, RawOutcome.FAILED, RawOutcome.MET],
    [RawOutcome.MET] * 10 + [RawOutcome.FAILED, RawOutcome.MET],
    [RawOutcome.MET] * 25 + [RawOutcome.FAILED, RawOutcome.FAILED, RawOutcome.FAILED],
    [RawOutcome.MET, RawOutcome.MET, RawOutcome.PAUSED, RawOutcome.MET, RawOutcome.FAILED],
    [RawOutcome.PAUSED, RawOutcome.PAUSED, RawOutcome.MET],
    [],
]


@pytest.mark.parametrize("entity_kind", ["habit", "allowance"])
@pytest.mark.parametrize("sequence", SEQUENCES, ids=lambda s: f"len{len(s)}")
def test_entity_period_outcomes_reproduce_the_intended_sequence(
    conn: sqlite3.Connection, entity_kind: str, sequence: list[RawOutcome]
):
    """The *identical* assertion, run for both entity kinds: what the
    entity module's own `period_outcomes_for` returns must equal the
    sequence the builder intended to construct."""
    builder = BUILDERS[entity_kind]
    entity_id, as_of = builder.build(conn, sequence, date(2026, 8, 1))
    observed = builder.period_outcomes_for(conn, entity_id, as_of)
    assert observed == sequence


@pytest.mark.parametrize("entity_kind", ["habit", "allowance"])
@pytest.mark.parametrize("sequence", SEQUENCES, ids=lambda s: f"len{len(s)}")
def test_entity_fold_matches_calling_fold_period_outcomes_directly(
    conn: sqlite3.Connection, entity_kind: str, sequence: list[RawOutcome]
):
    """The *identical* assertion, run for both entity kinds: folding the
    entity's own observed sequence must equal folding the intended
    sequence directly through the shared module -- proving the entity
    module adds no behaviour of its own on top of the shared fold."""
    builder = BUILDERS[entity_kind]
    entity_id, as_of = builder.build(conn, sequence, date(2026, 8, 1))
    observed = builder.period_outcomes_for(conn, entity_id, as_of)

    expected_result = fold_period_outcomes(sequence)
    observed_result = fold_period_outcomes(observed)
    assert observed_result == expected_result


def test_habit_and_allowance_produce_byte_for_byte_identical_fold_results(
    conn: sqlite3.Connection,
):
    """The strongest form of the proof: build the *same* sequence as
    both a Habit and an Allowance in the *same* database and assert
    their folded results are equal to each other, not merely each equal
    to the same expected value independently."""
    sequence = [RawOutcome.MET] * 10 + [RawOutcome.FAILED, RawOutcome.MET, RawOutcome.PAUSED]
    habit_id, habit_as_of = HabitBuilder().build(conn, sequence, date(2026, 8, 1))
    allowance_id, allowance_as_of = AllowanceBuilder().build(conn, sequence, date(2026, 8, 1))

    habit_raw = HabitBuilder().period_outcomes_for(conn, habit_id, habit_as_of)
    allowance_raw = AllowanceBuilder().period_outcomes_for(conn, allowance_id, allowance_as_of)

    assert fold_period_outcomes(habit_raw) == fold_period_outcomes(allowance_raw)
