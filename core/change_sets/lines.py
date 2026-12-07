"""A Change set line: its kind, its typed payload, and the parse that is the
boundary between the agent's JSON and everything else (ticket 166 D2/D3).

Each kind's payload is a frozen dataclass whose fields carry their own
parser in `metadata`, so one loop parses every kind and a field's type is
stated once (the parsers live in `core.change_sets.fields`). An id field
may be a `LineRef` to an earlier `*_create` line.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import MISSING, dataclass, fields
from datetime import date
from enum import StrEnum
from typing import Any

from core.allowances import AllowancePeriod, Direction
from core.change_sets.fields import (
    Id, boolean, integer, integer_list, iso_date, one_of, optional, ref, required, text,
    weekday_list, weight_word,
)
from core.economy.xp_rates import EconomyEntityKind
from core.goal_progress import LinkedKind
from core.goals import GoalKind, MeasureKind
from core.habits import ScheduleKind
from core.units import Unit


class LineKind(StrEnum):
    GOAL_CREATE = "goal_create"
    GOAL_EDIT = "goal_edit"
    GOAL_LINK = "goal_link"
    GOAL_UNLINK = "goal_unlink"
    HABIT_CREATE = "habit_create"
    HABIT_SUPERSEDE = "habit_supersede"
    HABIT_ARCHIVE = "habit_archive"
    ALLOWANCE_CREATE = "allowance_create"
    ALLOWANCE_SUPERSEDE = "allowance_supersede"
    ALLOWANCE_ARCHIVE = "allowance_archive"
    TASK_CREATE = "task_create"
    WEIGHT_SET = "weight_set"
    STANDING_FACT_ADD = "standing_fact_add"
    STANDING_FACT_RETIRE = "standing_fact_retire"
    HABIT_BACKFILL = "habit_backfill"
    HABIT_VOID = "habit_void"
    ENTRY_BACKFILL = "entry_backfill"
    ENTRY_VOID = "entry_void"
    READING_BACKFILL = "reading_backfill"
    HABIT_CORRECT = "habit_correct"
    ALLOWANCE_CORRECT = "allowance_correct"


# Lines that move closed periods (171 D2; LVTM-0042 "History may be rewritten
# only on your word"): each must cite the user's own words.
HISTORY_KINDS: frozenset[LineKind] = frozenset({
    LineKind.HABIT_BACKFILL, LineKind.HABIT_VOID, LineKind.ENTRY_BACKFILL, LineKind.ENTRY_VOID,
    LineKind.READING_BACKFILL, LineKind.HABIT_CORRECT, LineKind.ALLOWANCE_CORRECT,
})


def history_source_problem(kind: LineKind, reason_source: str) -> str | None:
    if kind in HISTORY_KINDS and reason_source != ReasonSource.CHAT:
        return "a history line needs your own words: reason_source must be 'chat'"
    return None


class ReasonSource(StrEnum):
    LOG = "log"
    CHAT = "chat"
    STANDING_FACT = "standing_fact"


# What each `*_create` kind makes, in the entity vocabulary `LinkedKind` and
# `EconomyEntityKind` share ("goal", "habit", "allowance", "task"), plus
# "standing_fact".
CREATES: Mapping[LineKind, str] = {
    LineKind.GOAL_CREATE: "goal",
    LineKind.HABIT_CREATE: "habit",
    LineKind.ALLOWANCE_CREATE: "allowance",
    LineKind.TASK_CREATE: "task",
    LineKind.STANDING_FACT_ADD: "standing_fact",
}


@dataclass(frozen=True)
class GoalCreate:
    area_id: int = required(integer)
    name: str = required(text)
    kind: GoalKind = required(one_of(GoalKind))
    target_date: date | None = optional(iso_date)
    review_cadence_days: int | None = optional(integer)
    unit: Unit | None = optional(one_of(Unit))
    measure_kind: MeasureKind | None = optional(one_of(MeasureKind))
    start_value: int | None = optional(integer)
    target_value: int | None = optional(integer)


@dataclass(frozen=True)
class GoalEdit:
    goal_id: Id = ref(entity="goal")
    name: str | None = optional(text)
    area_id: int | None = optional(integer)
    start_value: int | None = optional(integer)
    target_value: int | None = optional(integer)
    review_cadence_days: int | None = optional(integer)
    countdown: bool | None = optional(boolean)


@dataclass(frozen=True)
class GoalLink:
    goal_id: Id = ref(entity="goal")
    entity_kind: LinkedKind = required(one_of(LinkedKind))
    entity_id: Id = ref(entity_from="entity_kind")


@dataclass(frozen=True)
class HabitCreate:
    area_id: int = required(integer)
    name: str = required(text)
    schedule_kind: ScheduleKind = required(one_of(ScheduleKind))
    weekdays: tuple[int, ...] | None = optional(weekday_list)
    n_per_week: int | None = optional(integer)


@dataclass(frozen=True)
class HabitSupersede:
    habit_id: Id = ref(entity="habit")
    weekdays: tuple[int, ...] | None = optional(weekday_list)
    n_per_week: int | None = optional(integer)


@dataclass(frozen=True)
class HabitArchive:
    habit_id: Id = ref(entity="habit")


@dataclass(frozen=True)
class AllowanceCreate:
    area_id: int = required(integer)
    name: str = required(text)
    direction: Direction = required(one_of(Direction))
    period: AllowancePeriod = required(one_of(AllowancePeriod))
    unit: Unit = required(one_of(Unit))
    bound_amount: int = required(integer)


@dataclass(frozen=True)
class AllowanceSupersede:
    allowance_id: Id = ref(entity="allowance")
    new_amount: int = required(integer)


@dataclass(frozen=True)
class AllowanceArchive:
    allowance_id: Id = ref(entity="allowance")


@dataclass(frozen=True)
class TaskCreate:
    area_id: int = required(integer)
    body: str = required(text)
    due_date: date | None = optional(iso_date)


@dataclass(frozen=True)
class WeightSet:
    entity_kind: EconomyEntityKind = required(one_of(EconomyEntityKind))
    entity_id: Id = ref(entity_from="entity_kind")
    weight: int = required(weight_word)


@dataclass(frozen=True)
class StandingFactAdd:
    """`statement` in the agent's words; `quote` the user's, verbatim."""

    statement: str = required(text)
    quote: str = required(text)
    said_on: date = required(iso_date)


@dataclass(frozen=True)
class StandingFactRetire:
    fact_id: Id = ref(entity="standing_fact")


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


PAYLOADS: Mapping[LineKind, type] = {
    LineKind.GOAL_CREATE: GoalCreate,
    LineKind.GOAL_EDIT: GoalEdit,
    LineKind.GOAL_LINK: GoalLink,
    LineKind.GOAL_UNLINK: GoalLink,
    LineKind.HABIT_CREATE: HabitCreate,
    LineKind.HABIT_SUPERSEDE: HabitSupersede,
    LineKind.HABIT_ARCHIVE: HabitArchive,
    LineKind.ALLOWANCE_CREATE: AllowanceCreate,
    LineKind.ALLOWANCE_SUPERSEDE: AllowanceSupersede,
    LineKind.ALLOWANCE_ARCHIVE: AllowanceArchive,
    LineKind.TASK_CREATE: TaskCreate,
    LineKind.WEIGHT_SET: WeightSet,
    LineKind.STANDING_FACT_ADD: StandingFactAdd,
    LineKind.STANDING_FACT_RETIRE: StandingFactRetire,
    LineKind.HABIT_BACKFILL: HabitDay,
    LineKind.HABIT_VOID: HabitDay,
    LineKind.ENTRY_BACKFILL: EntryBackfill,
    LineKind.ENTRY_VOID: EntryVoid,
    LineKind.READING_BACKFILL: ReadingBackfill,
    LineKind.HABIT_CORRECT: HabitCorrect,
    LineKind.ALLOWANCE_CORRECT: AllowanceCorrect,
}


@dataclass(frozen=True)
class ParsedLine:
    position: int
    kind: LineKind
    payload: Any


def parse_line(kind: str, payload: Any) -> tuple[LineKind, Any]:
    """Parse one line's kind and payload, or raise `ValueError` naming the
    kind or field at fault."""
    try:
        line_kind = LineKind(kind)
    except ValueError:
        raise ValueError(f"unknown kind {kind!r}") from None
    if not isinstance(payload, dict):
        raise ValueError(f"payload must be an object, got {payload!r}")
    cls = PAYLOADS[line_kind]
    declared = {f.name: f for f in fields(cls)}
    unknown = sorted(set(payload) - set(declared))
    if unknown:
        raise ValueError(f"unknown field {unknown[0]!r} for {line_kind}")
    values: dict[str, Any] = {}
    for name, spec in declared.items():
        raw = payload.get(name)
        if raw is None:
            if spec.default is MISSING:
                raise ValueError(f"missing field {name!r} for {line_kind}")
            continue
        try:
            values[name] = spec.metadata["parse"](raw)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"field {name!r}: {exc}") from None
    return line_kind, cls(**values)
