"""The two versioned, as-of-the-date lookup tables the XP economy prices
against (ticket 26; CONTEXT.md "Weight"; LVTM-0013, LVTM-0024, LVTM-0026).

`xp_rate` is the base XP-per-unit rate for each earn event; `entity_weight`
is the effort multiplier (`1` light, `2` standard, `3` heavy) set *per
commitment* -- a Habit, an Allowance, a Goal and a Task each carry their
own, never a single global-per-kind value. Both mirror the Version
side-table shape phases 3/4 already established
(`habit_schedule_version`, `allowance_bound_version`): append a new row
with a fresh `effective_from`, never `UPDATE` an existing one
(LVTM-0013/LVTM-0026) -- retuning either table must never re-price a past
month, because `xp_rate`/`entity_weight` are now load-bearing for
*realized* XP, not only for the Forgone counterfactual.

Both lookups reuse `core.versions.resolve_as_of` -- the exact helper
`core.habits`/`core.allowances` already use for their own Version tables
-- rather than reimplementing the as-of-date binary-search-ish logic a
second time (the ticket's own instruction).

⚠️ No wall-clock calls anywhere in this module -- every function that
needs "today" takes it as an explicit `as_of_date`/`effective_from`
parameter.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from enum import Enum

from core.versions import resolve_as_of


class EconomyEntityKind(Enum):
    """What `entity_weight.entity_id` names -- the four kinds of thing
    this phase's earn table prices (CONTEXT.md "Weight"). Distinct from
    `core.goal_progress.LinkedKind`, which is a *link* vocabulary for a
    different relation; this one is the economy's own pricing key and
    additionally admits `GOAL`, matching the earn table's "dated Goal"
    row."""

    HABIT = "habit"
    ALLOWANCE = "allowance"
    GOAL = "goal"
    TASK = "task"


class XpEvent(Enum):
    """The four base-rate keys in `xp_rate` -- one per row of the earn
    table that has a *rate* (streak milestones are priced as a share of
    banked XP instead, per `core.economy.price`, and so are not an
    event here)."""

    HABIT_COMPLETION = "habit_completion"
    ALLOWANCE_PERIOD_MET = "allowance_period_met"
    GOAL_ACHIEVED = "goal_achieved"
    TASK_COMPLETED = "task_completed"


# The effort multiplier an entity prices at when no `entity_weight` row
# has ever been written for it -- "standard", so every commitment is
# priced from day one with no mandatory setup step (09's own default).
DEFAULT_WEIGHT = 2

_VALID_WEIGHTS = frozenset({1, 2, 3})


# ---------------------------------------------------------------------------
# xp_rate
# ---------------------------------------------------------------------------


def set_xp_rate(conn: sqlite3.Connection, event: XpEvent, xp: int, effective_from: date) -> int:
    """Append a new `xp_rate` row -- the *only* way this table is ever
    written. There is deliberately no `update_xp_rate`: retuning is
    always a Supersede (a fresh `effective_from`), never an in-place
    edit, because an edit here would silently re-price every past month
    that reads it (LVTM-0013)."""
    if isinstance(xp, bool) or not isinstance(xp, int):
        raise TypeError(f"xp must be int, got {type(xp).__name__}")
    cursor = conn.execute(
        "INSERT INTO xp_rate (event, xp, effective_from) VALUES (?, ?, ?)",
        (event.value, xp, effective_from.isoformat()),
    )
    rate_id = cursor.lastrowid
    if rate_id is None:
        raise RuntimeError("INSERT into xp_rate did not produce a row id")
    conn.commit()
    return rate_id


def xp_rate_as_of(conn: sqlite3.Connection, event: XpEvent, as_of_date: date) -> int:
    """The `xp_rate` in force for `event` on `as_of_date` -- as-of-the-
    date, never as-of-now (LVTM-0024). Raises if no row is in force yet,
    matching `core.versions.resolve_as_of`'s own behaviour for an entity
    that "did not exist yet at `as_of`" -- the seed migration lays down a
    row effective from 2020-01-01, well before any real domain date this
    system will ever price, so this should never fire in practice."""
    rows = conn.execute(
        "SELECT * FROM xp_rate WHERE event = ? ORDER BY effective_from, id",
        (event.value,),
    ).fetchall()
    if not rows:
        raise ValueError(f"no xp_rate row exists for event {event.value!r}")
    return int(resolve_as_of(rows, as_of_date)["xp"])


# ---------------------------------------------------------------------------
# entity_weight
# ---------------------------------------------------------------------------


def set_entity_weight(
    conn: sqlite3.Connection,
    entity_kind: EconomyEntityKind,
    entity_id: int,
    weight: int,
    effective_from: date,
) -> int:
    """Append a new `entity_weight` row for one commitment -- the only
    way this table is ever written, for the same reason `set_xp_rate`
    has no update counterpart."""
    if weight not in _VALID_WEIGHTS:
        raise ValueError(f"weight must be 1 (light), 2 (standard) or 3 (heavy); got {weight!r}")
    cursor = conn.execute(
        "INSERT INTO entity_weight (entity_kind, entity_id, weight, effective_from) "
        "VALUES (?, ?, ?, ?)",
        (entity_kind.value, entity_id, weight, effective_from.isoformat()),
    )
    row_id = cursor.lastrowid
    if row_id is None:
        raise RuntimeError("INSERT into entity_weight did not produce a row id")
    conn.commit()
    return row_id


def entity_weight_as_of(
    conn: sqlite3.Connection,
    entity_kind: EconomyEntityKind,
    entity_id: int,
    as_of_date: date,
) -> int:
    """The weight in force for one commitment on `as_of_date`, or
    `DEFAULT_WEIGHT` (standard) if no `entity_weight` row has ever been
    written for it -- unlike `xp_rate_as_of`, this does NOT raise on an
    empty history, so a freshly created Habit/Allowance/Goal/Task prices
    correctly with zero setup."""
    rows = conn.execute(
        "SELECT * FROM entity_weight WHERE entity_kind = ? AND entity_id = ? "
        "ORDER BY effective_from, id",
        (entity_kind.value, entity_id),
    ).fetchall()
    candidates = [r for r in rows if date.fromisoformat(r["effective_from"]) <= as_of_date]
    if not candidates:
        return DEFAULT_WEIGHT
    return int(resolve_as_of(candidates, as_of_date)["weight"])
