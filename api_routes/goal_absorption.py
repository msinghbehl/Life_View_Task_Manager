"""Goal absorption (LVTM-0019): "a Goal absorbs what serves it" -- its
linked Habits, Allowances and Tasks render **inside** its `GoalProgress`
block and nowhere else *on a surface that renders a Goal block at all*.

⚠️ **This is a per-surface composition rule, not a global visibility
rule** -- the ticket's own named real bug, caught in spec. The mechanical
test this module encodes: a surface renders a Goal block iff its scope
names one or more specific Areas (`Scope.all_areas is False`) -- that is
exactly what an "area view" is (LVTM-0017/LVTM-0020), and it is the only
kind of surface this grammar ever renders a Goal block on. `Today`
(LVTM-0020) is `all_areas=True` at `window=today` and renders no Goal
block at all, so nothing is ever absorbed there -- the identical Habit
shows up completely normally.

`absorbed_entity_ids` is the single function every standalone list widget
(`StreakPanel`, `RemainingGauge`, and `FilteredList` for Tasks) calls to
find out which entity ids to exclude from its own listing *before*
composing its response -- it never decides absorption itself, so the one
rule lives in one place.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from core.goal_progress import LinkedKind, linked_entity_ids
from core.views import Scope


@dataclass(frozen=True)
class AbsorbedIds:
    habit_ids: frozenset[int]
    allowance_ids: frozenset[int]
    task_ids: frozenset[int]


_EMPTY = AbsorbedIds(frozenset(), frozenset(), frozenset())


def _live_goal_ids_in_areas(conn: sqlite3.Connection, area_ids: frozenset[int]) -> list[int]:
    if not area_ids:
        return []
    placeholders = ",".join("?" for _ in area_ids)
    rows = conn.execute(
        f"SELECT id FROM goal_live WHERE area_id IN ({placeholders})",
        tuple(area_ids),
    ).fetchall()
    return [int(r["id"]) for r in rows]


def absorbed_entity_ids(conn: sqlite3.Connection, scope: Scope) -> AbsorbedIds:
    """Every Habit/Allowance/Task id absorbed into some Goal's block,
    for Goals tagged with one of `scope`'s Areas.

    Returns all-empty for `scope.all_areas is True` -- an all-Areas
    surface (`Today`, `Growth`) renders no Goal block, so it has nothing
    to absorb into (LVTM-0019's "a surface rendering no Goal block has
    nothing to absorb into", read literally: *nothing* is absorbed, full
    visibility everywhere)."""
    if scope.all_areas:
        return _EMPTY

    goal_ids = _live_goal_ids_in_areas(conn, scope.area_ids)
    if not goal_ids:
        return _EMPTY

    habit_ids: set[int] = set()
    allowance_ids: set[int] = set()
    task_ids: set[int] = set()
    for goal_id in goal_ids:
        habit_ids.update(linked_entity_ids(conn, goal_id, LinkedKind.HABIT))
        allowance_ids.update(linked_entity_ids(conn, goal_id, LinkedKind.ALLOWANCE))
        task_ids.update(linked_entity_ids(conn, goal_id, LinkedKind.TASK))

    return AbsorbedIds(
        habit_ids=frozenset(habit_ids),
        allowance_ids=frozenset(allowance_ids),
        task_ids=frozenset(task_ids),
    )
