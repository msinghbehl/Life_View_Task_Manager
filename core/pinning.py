"""`pinned` -- lives on the Habit, Allowance, Goal or Area row itself,
never on a view (ticket 27; CONTEXT.md "Pinned"; LVTM-0010).

A new module rather than an edit to `core/habits.py`, `core/allowances.py`,
`core/goals.py` or `core/areas.py` -- this phase's own instructions leave
those phase 1-5 files untouched except for the narrow, additive `pinned`
column migration (`migrations/0010_pinned_columns.sql`). Every function
here is a thin, table-generic read/write against that one column, keyed
by an explicit `PinnableKind` rather than a Python-level registry --
mirroring `core.areas._discover_area_bearing_tables`'s own preference for
reading the schema/an explicit map over trusting whatever happens to be
imported.

Pinning a Habit or Allowance moves it first in `StreakPanel`/
`RemainingGauge`; pinning a Goal moves it first in `GoalProgress`; pinning
an Area moves it first wherever Areas themselves are listed. One write,
every surface -- never a per-view setting.
"""
from __future__ import annotations

import sqlite3
from enum import Enum


class PinnableKind(Enum):
    HABIT = "habit"
    ALLOWANCE = "allowance"
    GOAL = "goal"
    AREA = "area"


# Table names are drawn only from this fixed enum-backed map, never from
# caller-supplied text, so building SQL with an f-string here carries none
# of the injection risk `core.areas.retire_area` has to guard against for
# schema-discovered table names.
_TABLE: dict[PinnableKind, str] = {
    PinnableKind.HABIT: "habit",
    PinnableKind.ALLOWANCE: "allowance",
    PinnableKind.GOAL: "goal",
    PinnableKind.AREA: "area",
}


def set_pinned(
    conn: sqlite3.Connection, kind: PinnableKind, entity_id: int, pinned: bool
) -> None:
    """Toggle `pinned` on one entity row -- the one write that makes it
    sort first on every surface it appears on."""
    table = _TABLE[kind]
    cursor = conn.execute(
        f"UPDATE {table} SET pinned = ? WHERE id = ?",
        (1 if pinned else 0, entity_id),
    )
    if cursor.rowcount == 0:
        raise ValueError(f"{kind.value} id={entity_id} does not exist")
    conn.commit()


def is_pinned(conn: sqlite3.Connection, kind: PinnableKind, entity_id: int) -> bool:
    table = _TABLE[kind]
    row = conn.execute(f"SELECT pinned FROM {table} WHERE id = ?", (entity_id,)).fetchone()
    if row is None:
        raise ValueError(f"{kind.value} id={entity_id} does not exist")
    return bool(row["pinned"])
