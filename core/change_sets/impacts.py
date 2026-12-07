"""The impact a Change set line shows beside it (ticket 166 D5): plain text
built only from figures read on the dry run's copy, never model text and
never the wall clock.

Each kind's function runs *before* the line is applied and returns the
renderer to call *after*, with the id the line created (or `None`), so the
before figures and the after figures come from the same copy.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Callable, Mapping
from datetime import date
from typing import Any

from core import allowance_log, habit_log
from core.allowances import Direction, bound_versions_for, get_allowance_or_raise
from core.areas import get_area
from core.change_sets.fields import WEIGHTS
from core.change_sets.lines import LineKind
from core.economy.xp_rates import entity_weight_as_of
from core.goals import GoalKind, get_goal_or_raise
from core.habits import ScheduleKind, get_habit_or_raise, schedule_versions_for
from core.items import get_item_or_raise
from core.standing_facts import get_fact
from core.units import Unit
from core.versions import next_day_boundary

Render = Callable[[sqlite3.Connection, int | None], str]

_WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_WEIGHT_NAMES = {v: k for k, v in WEIGHTS.items()}
_GOAL_EDIT_FIELDS = ("name", "area_id", "start_value", "target_value", "review_cadence_days", "countdown")


def _area(conn: sqlite3.Connection, area_id: int) -> str:
    area = get_area(conn, area_id)
    return area["label"] if area is not None else f"Area #{area_id}"


def _name(conn: sqlite3.Connection, entity: str, entity_id: int) -> str:
    if entity == "goal":
        return get_goal_or_raise(conn, entity_id)["name"]
    if entity == "habit":
        return get_habit_or_raise(conn, entity_id)["name"]
    if entity == "allowance":
        return get_allowance_or_raise(conn, entity_id)["name"]
    return get_item_or_raise(conn, entity_id)["body"]


def schedule_text(version: sqlite3.Row) -> str:
    if version["schedule_kind"] == ScheduleKind.WEEKDAY_SET.value:
        return " ".join(_WEEKDAYS[int(d)] for d in version["weekdays"].split(","))
    return f"{version['n_per_week']}×/week"


def _amount(unit: Unit, amount: int) -> str:
    return f"{unit.format(amount)} {unit.value}"


def _goal_create(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    def render(copy: sqlite3.Connection, goal_id: int | None) -> str:
        goal = get_goal_or_raise(copy, goal_id)
        if GoalKind(goal["kind"]) is GoalKind.DATED:
            permanent = f"Dated, target {goal['target_date']}"
        else:
            permanent = "Open-ended"
        if goal["unit"] is not None:
            permanent += f"; measure {goal['measure_kind']} in {goal['unit']}"
        return f'New Goal "{goal["name"]}" in {_area(copy, goal["area_id"])}.\nPermanent: {permanent}.'
    return render


def _goal_edit_value(conn: sqlite3.Connection, name: str, value: Any) -> str:
    if name == "area_id":
        return _area(conn, value)
    if name == "countdown":
        return "on" if value else "off"
    return str(value)


def _goal_edit(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    before = get_goal_or_raise(conn, p.goal_id)

    def render(copy: sqlite3.Connection, _: int | None) -> str:
        after = get_goal_or_raise(copy, p.goal_id)
        changed = [
            f"{name}: {_goal_edit_value(copy, name, before[name])} → "
            f"{_goal_edit_value(copy, name, after[name])}"
            for name in _GOAL_EDIT_FIELDS
            if before[name] != after[name]
        ]
        if not changed:
            raise ValueError("this goal_edit changes nothing")
        return "\n".join(changed)
    return render


def _link(verb: str) -> Callable[[sqlite3.Connection, Any, date], Render]:
    def impact(conn: sqlite3.Connection, p: Any, today: date) -> Render:
        def render(copy: sqlite3.Connection, _: int | None) -> str:
            served = _name(copy, p.entity_kind.value, p.entity_id)
            return f'"{served}" {verb} "{_name(copy, "goal", p.goal_id)}".'
        return render
    return impact


def _habit_create(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    def render(copy: sqlite3.Connection, habit_id: int | None) -> str:
        habit = get_habit_or_raise(copy, habit_id)
        version = schedule_versions_for(copy, habit_id)[0]
        if version["schedule_kind"] == ScheduleKind.WEEKDAY_SET.value:
            permanent = f"schedule {schedule_text(version)}"
        else:
            resets = date.fromisoformat(habit["anchor_date"]).strftime("%A")
            permanent = f"schedule {version['n_per_week']}× per week, week resets {resets}s"
        return (
            f'New Habit "{habit["name"]}" in {_area(copy, habit["area_id"])}, '
            f'from {version["effective_from"]}.\nPermanent: {permanent}.'
        )
    return render


def _habit_supersede(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    before = schedule_text(schedule_versions_for(conn, p.habit_id)[-1])

    def render(copy: sqlite3.Connection, _: int | None) -> str:
        after = schedule_versions_for(copy, p.habit_id)[-1]
        return f"From {after['effective_from']}: {before} → {schedule_text(after)}"
    return render


def _habit_archive(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    streak = habit_log.current_streak(conn, p.habit_id, today)
    best = habit_log.best_streak(conn, p.habit_id, today)
    kind = schedule_versions_for(conn, p.habit_id)[-1]["schedule_kind"]
    word = "day" if kind == ScheduleKind.WEEKDAY_SET.value else "week"
    ends = f"Ends a {streak}-{word} streak" if streak else "No running streak"
    return lambda copy, _: f"{ends}; Best {best} unchanged."


def _allowance_create(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    def render(copy: sqlite3.Connection, allowance_id: int | None) -> str:
        row = get_allowance_or_raise(copy, allowance_id)
        version = bound_versions_for(copy, allowance_id)[0]
        unit = Unit(row["unit"])
        direction = "Cap (spend down to)" if row["direction"] == Direction.CAP.value else "Floor (build up to)"
        return (
            f'New Allowance "{row["name"]}" in {_area(copy, row["area_id"])}, '
            f'from {version["effective_from"]}, bound {_amount(unit, version["amount"])}.\n'
            f"Permanent: {direction}, per {row['period']}, {unit.value}."
        )
    return render


def _allowance_supersede(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    unit = Unit(get_allowance_or_raise(conn, p.allowance_id)["unit"])
    before = bound_versions_for(conn, p.allowance_id)[-1]["amount"]

    def render(copy: sqlite3.Connection, _: int | None) -> str:
        after = bound_versions_for(copy, p.allowance_id)[-1]
        return (
            f"From {after['effective_from']}: {unit.format(before)} → "
            f"{_amount(unit, after['amount'])}"
        )
    return render


def _allowance_archive(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    streak = allowance_log.current_streak(conn, p.allowance_id, today)
    period = get_allowance_or_raise(conn, p.allowance_id)["period"]
    ends = f"ends a {streak}-{period} streak" if streak else "no running streak"

    def render(copy: sqlite3.Connection, _: int | None) -> str:
        archived_from = get_allowance_or_raise(copy, p.allowance_id)["archived_from"]
        return f"Stops being due from {archived_from}; {ends}."
    return render


def _task_create(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    def render(copy: sqlite3.Connection, item_id: int | None) -> str:
        item = get_item_or_raise(copy, item_id)
        due = f", due {item['due_date']}" if item["due_date"] else ""
        return f'New Task "{item["body"]}" in {_area(copy, item["area_id"])}{due}.'
    return render


def _weight_set(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    effective_from = next_day_boundary(today)
    before = entity_weight_as_of(conn, p.entity_kind, p.entity_id, effective_from)

    def render(copy: sqlite3.Connection, _: int | None) -> str:
        after = entity_weight_as_of(copy, p.entity_kind, p.entity_id, effective_from)
        return f"From {effective_from}: weight {_WEIGHT_NAMES[before]} → {_WEIGHT_NAMES[after]}."
    return render


def _standing_fact_add(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    def render(copy: sqlite3.Connection, fact_id: int | None) -> str:
        fact = get_fact(copy, fact_id)
        return f'Remember: "{fact.statement}" — you said ({fact.said_on}): "{fact.quote}".'
    return render


def _standing_fact_retire(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    fact = get_fact(conn, p.fact_id)
    return lambda copy, _: f'Forget: "{fact.statement}" (remembered since {fact.said_on}).'


IMPACTS: Mapping[LineKind, Callable[[sqlite3.Connection, Any, date], Render]] = {
    LineKind.GOAL_CREATE: _goal_create,
    LineKind.GOAL_EDIT: _goal_edit,
    LineKind.GOAL_LINK: _link("now serves"),
    LineKind.GOAL_UNLINK: _link("no longer serves"),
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
}
