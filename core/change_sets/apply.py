"""`apply_line`: the one place a Change set line touches a core writer
(ticket 166 D2). The dry run and the real apply both call it.

Writers are called through their modules so a test can patch the writer a
line uses.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Callable, Mapping
from dataclasses import fields, replace
from datetime import date
from typing import Any

from core import (
    allowances, entries, goal_progress, goal_readings, goals, goals_edit, habit_log, habits, items,
    standing_facts,
)
from core.change_sets.fields import LineRef
from core.change_sets import backfill_days
from core.change_sets.cardio_apply import CARDIO_WRITERS
from core.change_sets.program_apply import PROGRAM_WRITERS
from core.change_sets.system_apply import SYSTEM_WRITERS
from core.change_sets.lines import (
    AllowanceArchive, AllowanceCorrect, AllowanceCreate, AllowanceSupersede, EntryBackfill,
    EntryVoid, GoalCreate, GoalEdit, GoalLink, HabitArchive, HabitCorrect, HabitCreate, HabitDay,
    HabitSupersede, LineKind, ParsedLine, ReadingBackfill, StandingFactAdd, StandingFactRetire,
    TaskCreate, WeightSet,
)
from core.economy import xp_rates
from core.sources import Source
from core.versions import next_day_boundary


def resolve(payload: Any, refs: Mapping[int, int]) -> Any:
    """The payload with every `LineRef` replaced by the id its line created."""
    resolved = {
        f.name: refs[value.line]
        for f in fields(payload)
        if isinstance(value := getattr(payload, f.name), LineRef)
    }
    return replace(payload, **resolved)


def _goal_create(conn: sqlite3.Connection, p: GoalCreate, today: date, source: Source, line_id: int | None) -> int:
    return goals.create_goal(
        conn, p.area_id, p.name, p.kind, target_date=p.target_date,
        review_cadence_days=p.review_cadence_days, unit=p.unit, measure_kind=p.measure_kind,
        start_value=p.start_value, target_value=p.target_value,
    )


def _goal_edit(conn: sqlite3.Connection, p: GoalEdit, today: date, source: Source, line_id: int | None) -> None:
    goals_edit.edit_goal(
        conn, p.goal_id, name=p.name, area_id=p.area_id, start_value=p.start_value,
        target_value=p.target_value, review_cadence_days=p.review_cadence_days,
        countdown=p.countdown, today=today,
    )


def _goal_link(conn: sqlite3.Connection, p: GoalLink, today: date, source: Source, line_id: int | None) -> None:
    goal_progress.link_to_goal(conn, p.goal_id, p.entity_kind, p.entity_id)


def _goal_unlink(conn: sqlite3.Connection, p: GoalLink, today: date, source: Source, line_id: int | None) -> None:
    goal_progress.unlink_from_goal(conn, p.goal_id, p.entity_kind, p.entity_id)


def _habit_create(conn: sqlite3.Connection, p: HabitCreate, today: date, source: Source, line_id: int | None) -> int:
    return habits.create_habit(
        conn, p.area_id, p.name, p.schedule_kind, today,
        weekdays=p.weekdays, n_per_week=p.n_per_week,
    )


def _habit_supersede(conn: sqlite3.Connection, p: HabitSupersede, today: date, source: Source, line_id: int | None) -> None:
    habits.supersede_schedule(conn, p.habit_id, today, weekdays=p.weekdays, n_per_week=p.n_per_week)


def _habit_archive(conn: sqlite3.Connection, p: HabitArchive, today: date, source: Source, line_id: int | None) -> None:
    habits.delete_habit(conn, p.habit_id)


def _allowance_create(conn: sqlite3.Connection, p: AllowanceCreate, today: date, source: Source, line_id: int | None) -> int:
    return allowances.create_allowance(
        conn, p.area_id, p.name, p.direction, p.period, p.unit, p.bound_amount, today,
    )


def _allowance_supersede(
    conn: sqlite3.Connection, p: AllowanceSupersede, today: date, source: Source,
    line_id: int | None,
) -> None:
    allowances.supersede_bound(conn, p.allowance_id, p.new_amount, today)


def _allowance_archive(conn: sqlite3.Connection, p: AllowanceArchive, today: date, source: Source, line_id: int | None) -> None:
    allowances.archive_allowance(conn, p.allowance_id, next_day_boundary(today))


def _task_create(conn: sqlite3.Connection, p: TaskCreate, today: date, source: Source, line_id: int | None) -> int:
    return items.create_item(
        conn, items.Kind.TASK, p.body, p.area_id, p.due_date, source=source, today=today,
    )


def _weight_set(conn: sqlite3.Connection, p: WeightSet, today: date, source: Source, line_id: int | None) -> None:
    xp_rates.set_entity_weight(conn, p.entity_kind, p.entity_id, p.weight, next_day_boundary(today))


def _standing_fact_add(
    conn: sqlite3.Connection, p: StandingFactAdd, today: date, source: Source, line_id: int | None
) -> int:
    if p.said_on > today:
        raise ValueError(f"said_on {p.said_on} is after today, {today}")
    return standing_facts.add_fact(conn, p.statement, p.quote, p.said_on, line_id)


def _standing_fact_retire(
    conn: sqlite3.Connection, p: StandingFactRetire, today: date, source: Source, line_id: int | None
) -> None:
    standing_facts.retire_fact(conn, p.fact_id, line_id)


def _habit_backfill(conn: sqlite3.Connection, p: HabitDay, today: date, source: Source, line_id: int | None) -> None:
    backfill_days.habit_day(conn, p.habit_id, p.completed_on, today)
    habit_log.log_completion(conn, p.habit_id, p.completed_on, today, source=source)


def _habit_void(conn: sqlite3.Connection, p: HabitDay, today: date, source: Source, line_id: int | None) -> None:
    habit_log.void_completion(conn, p.habit_id, p.completed_on, today)


def _entry_backfill(conn: sqlite3.Connection, p: EntryBackfill, today: date, source: Source, line_id: int | None) -> None:
    backfill_days.entry_day(conn, p.allowance_ids, p.occurred_on, today)
    entries.create_entry(
        conn, p.amount, p.unit, p.occurred_on, p.allowance_ids, today, p.note, source=source,
    )


def _entry_void(conn: sqlite3.Connection, p: EntryVoid, today: date, source: Source, line_id: int | None) -> None:
    entries.void_entry(conn, p.entry_id, today)


def _reading_backfill(conn: sqlite3.Connection, p: ReadingBackfill, today: date, source: Source, line_id: int | None) -> None:
    backfill_days.reading_day(conn, p.goal_id, p.occurred_on, today)
    goal_readings.add_reading(conn, p.goal_id, p.amount, p.occurred_on, today, p.note, source=source)


def _habit_correct(conn: sqlite3.Connection, p: HabitCorrect, today: date, source: Source, line_id: int | None) -> None:
    habits.correct_schedule(
        conn, p.habit_id, p.version_id, today, weekdays=p.weekdays, n_per_week=p.n_per_week,
    )


def _allowance_correct(
    conn: sqlite3.Connection, p: AllowanceCorrect, today: date, source: Source, line_id: int | None
) -> None:
    allowances.correct_bound(conn, p.allowance_id, p.version_id, p.amount, today)


Writer = Callable[[sqlite3.Connection, Any, date, Source, int | None], int | None]

_WRITERS: Mapping[LineKind, Writer] = {
    LineKind.GOAL_CREATE: _goal_create,
    LineKind.GOAL_EDIT: _goal_edit,
    LineKind.GOAL_LINK: _goal_link,
    LineKind.GOAL_UNLINK: _goal_unlink,
    LineKind.HABIT_CREATE: _habit_create,
    LineKind.HABIT_SUPERSEDE: _habit_supersede,
    LineKind.HABIT_ARCHIVE: _habit_archive,
    LineKind.ALLOWANCE_CREATE: _allowance_create,
    LineKind.ALLOWANCE_SUPERSEDE: _allowance_supersede,
    LineKind.ALLOWANCE_ARCHIVE: _allowance_archive,
    LineKind.TASK_CREATE: _task_create,
    LineKind.WEIGHT_SET: _weight_set,
    LineKind.STANDING_FACT_ADD: _standing_fact_add,
    LineKind.STANDING_FACT_RETIRE: _standing_fact_retire,
    LineKind.HABIT_BACKFILL: _habit_backfill,
    LineKind.HABIT_VOID: _habit_void,
    LineKind.ENTRY_BACKFILL: _entry_backfill,
    LineKind.ENTRY_VOID: _entry_void,
    LineKind.READING_BACKFILL: _reading_backfill,
    LineKind.HABIT_CORRECT: _habit_correct,
    LineKind.ALLOWANCE_CORRECT: _allowance_correct,
    **PROGRAM_WRITERS,
    **SYSTEM_WRITERS,
    **CARDIO_WRITERS,
}


def apply_line(
    conn: sqlite3.Connection, line: ParsedLine, refs: Mapping[int, int], today: date, source: Source,
    *, line_id: int | None,
) -> int | None:
    """Write one line through its core writer. Returns the id a `*_create`
    line made, else `None`. `line_id` is the stored `change_set_line` on the
    live apply, `None` on the dry run's copy."""
    return _WRITERS[line.kind](conn, resolve(line.payload, refs), today, source, line_id)
