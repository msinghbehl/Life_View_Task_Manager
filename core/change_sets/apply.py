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

from core import allowances, goal_progress, goals, goals_edit, habits, items
from core.change_sets.lines import (
    AllowanceArchive, AllowanceCreate, AllowanceSupersede, GoalCreate, GoalEdit, GoalLink,
    HabitArchive, HabitCreate, HabitSupersede, LineKind, LineRef, ParsedLine, TaskCreate,
    WeightSet,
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


def _goal_create(conn: sqlite3.Connection, p: GoalCreate, today: date, source: Source) -> int:
    return goals.create_goal(
        conn, p.area_id, p.name, p.kind, target_date=p.target_date,
        review_cadence_days=p.review_cadence_days, unit=p.unit, measure_kind=p.measure_kind,
        start_value=p.start_value, target_value=p.target_value,
    )


def _goal_edit(conn: sqlite3.Connection, p: GoalEdit, today: date, source: Source) -> None:
    goals_edit.edit_goal(
        conn, p.goal_id, name=p.name, area_id=p.area_id, start_value=p.start_value,
        target_value=p.target_value, review_cadence_days=p.review_cadence_days,
        countdown=p.countdown, today=today,
    )


def _goal_link(conn: sqlite3.Connection, p: GoalLink, today: date, source: Source) -> None:
    goal_progress.link_to_goal(conn, p.goal_id, p.entity_kind, p.entity_id)


def _goal_unlink(conn: sqlite3.Connection, p: GoalLink, today: date, source: Source) -> None:
    goal_progress.unlink_from_goal(conn, p.goal_id, p.entity_kind, p.entity_id)


def _habit_create(conn: sqlite3.Connection, p: HabitCreate, today: date, source: Source) -> int:
    return habits.create_habit(
        conn, p.area_id, p.name, p.schedule_kind, today,
        weekdays=p.weekdays, n_per_week=p.n_per_week,
    )


def _habit_supersede(conn: sqlite3.Connection, p: HabitSupersede, today: date, source: Source) -> None:
    habits.supersede_schedule(conn, p.habit_id, today, weekdays=p.weekdays, n_per_week=p.n_per_week)


def _habit_archive(conn: sqlite3.Connection, p: HabitArchive, today: date, source: Source) -> None:
    habits.delete_habit(conn, p.habit_id)


def _allowance_create(conn: sqlite3.Connection, p: AllowanceCreate, today: date, source: Source) -> int:
    return allowances.create_allowance(
        conn, p.area_id, p.name, p.direction, p.period, p.unit, p.bound_amount, today,
    )


def _allowance_supersede(
    conn: sqlite3.Connection, p: AllowanceSupersede, today: date, source: Source
) -> None:
    allowances.supersede_bound(conn, p.allowance_id, p.new_amount, today)


def _allowance_archive(conn: sqlite3.Connection, p: AllowanceArchive, today: date, source: Source) -> None:
    allowances.archive_allowance(conn, p.allowance_id, next_day_boundary(today))


def _task_create(conn: sqlite3.Connection, p: TaskCreate, today: date, source: Source) -> int:
    return items.create_item(
        conn, items.Kind.TASK, p.body, p.area_id, p.due_date, source=source, today=today,
    )


def _weight_set(conn: sqlite3.Connection, p: WeightSet, today: date, source: Source) -> None:
    xp_rates.set_entity_weight(conn, p.entity_kind, p.entity_id, p.weight, next_day_boundary(today))


_WRITERS: Mapping[LineKind, Callable[[sqlite3.Connection, Any, date, Source], int | None]] = {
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
}


def apply_line(
    conn: sqlite3.Connection, line: ParsedLine, refs: Mapping[int, int], today: date, source: Source
) -> int | None:
    """Write one line through its core writer. Returns the id a `*_create`
    line made, else `None`."""
    return _WRITERS[line.kind](conn, resolve(line.payload, refs), today, source)
