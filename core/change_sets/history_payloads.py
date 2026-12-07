"""The payloads of the lines that rewrite history (ticket 171 D1)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from core.change_sets.fields import integer, integer_list, iso_date, one_of, optional, required, text, weekday_list
from core.units import Unit


@dataclass(frozen=True)
class HabitDay:
    """A Completion, by the Habit and the day it is for."""

    habit_id: int = required(integer)
    completed_on: date = required(iso_date)


@dataclass(frozen=True)
class EntryBackfill:
    allowance_ids: tuple[int, ...] = required(integer_list)
    amount: int = required(integer)
    unit: Unit = required(one_of(Unit))
    occurred_on: date = required(iso_date)
    note: str | None = optional(text)


@dataclass(frozen=True)
class EntryVoid:
    entry_id: int = required(integer)


@dataclass(frozen=True)
class ReadingBackfill:
    goal_id: int = required(integer)
    amount: int = required(integer)
    occurred_on: date = required(iso_date)
    note: str | None = optional(text)


@dataclass(frozen=True)
class HabitCorrect:
    habit_id: int = required(integer)
    version_id: int = required(integer)
    weekdays: tuple[int, ...] | None = optional(weekday_list)
    n_per_week: int | None = optional(integer)


@dataclass(frozen=True)
class AllowanceCorrect:
    allowance_id: int = required(integer)
    version_id: int = required(integer)
    amount: int = required(integer)
