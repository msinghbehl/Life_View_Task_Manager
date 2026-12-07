"""The equipment inventory -- which of the 12 `exercise.equipment` classes
are available to train with right now (ticket 112a; migration
`0032_equipment_inventory.sql`).

Discovered by use, not by a survey screen: the inventory starts at a
typical apartment-gym default (seeded in the migration itself) and is
only ever toggled from `/train`'s "⊘ not available here" affordance (110,
not this ticket) or the Program form. `barbell` starts OFF -- see the
migration's header for why.

⚠️ Not versioned (LVTM-0024's test) and not soft-deletable -- see the
migration's header for both arguments in full. In short: no closed-period
fold reads this table as-of-a-date (it's consulted live), and nothing
references a row by foreign key for a soft-delete to protect. Toggling
`available` is a plain in-place flag flip, the same treatment
`habit_pause.reason`/`session_rir.rir` already get elsewhere in this
codebase: recorded, overwritten, never folded.

`filter_available`/`available_exercises` are the one piece ticket 112
actually needs this module for: resolving the apartment-gym default
against the Exercise library so a seeded Slot's equipment class is never
silently unusable. The full suggestion/re-suggest flow this inventory
ultimately drives is ticket 110's job, not this one.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Iterable

from core.training.exercises import EQUIPMENT, list_live_exercises

# The apartment-gym default (migration `0032`'s own seed, repeated here
# only so a test can assert the two never drift apart -- the migration
# file is frozen the moment it's applied, so this constant is the one
# place a human reads the default back without reaching for sqlite3).
DEFAULT_AVAILABLE = frozenset({
    "dumbbell", "machine", "cable", "body only", "other", "kettlebells",
})


def _validate_equipment(equipment: str) -> None:
    if equipment not in EQUIPMENT:
        raise ValueError(f"equipment {equipment!r} is not one of {sorted(EQUIPMENT)}")


def list_inventory(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Every equipment class and its current availability, alphabetical."""
    return conn.execute(
        "SELECT * FROM equipment_inventory ORDER BY equipment"
    ).fetchall()


def is_available(conn: sqlite3.Connection, equipment: str) -> bool:
    """Whether `equipment` is marked available right now. Raises if
    `equipment` is off the fixed 12-value list -- there is always exactly
    one row per class (the migration seeds all 12), so a miss here means
    a typo, never a legitimately-missing row."""
    _validate_equipment(equipment)
    row = conn.execute(
        "SELECT available FROM equipment_inventory WHERE equipment = ?", (equipment,)
    ).fetchone()
    if row is None:
        raise RuntimeError(
            f"equipment_inventory has no row for {equipment!r} -- migration 0032 "
            "seeds all 12 classes; this should be unreachable"
        )
    return bool(row["available"])


def set_available(conn: sqlite3.Connection, equipment: str, available: bool) -> None:
    """Toggle one equipment class. ⚠️ Refuses a write that would change
    nothing (CLAUDE.md: "a write that changes nothing must never answer
    ok") -- marking an already-available class available again is a
    no-op the caller should notice, not a silent success."""
    _validate_equipment(equipment)
    current = is_available(conn, equipment)
    if current == available:
        state = "available" if available else "unavailable"
        raise ValueError(f"{equipment!r} is already marked {state}")
    conn.execute(
        "UPDATE equipment_inventory SET available = ? WHERE equipment = ?",
        (1 if available else 0, equipment),
    )
    conn.commit()


def available_equipment(conn: sqlite3.Connection) -> frozenset[str]:
    """The set of equipment classes currently marked available."""
    return frozenset(
        row["equipment"] for row in list_inventory(conn) if row["available"]
    )


def filter_available(
    conn: sqlite3.Connection, exercises: Iterable[sqlite3.Row]
) -> list[sqlite3.Row]:
    """Keep only exercises this inventory can actually perform right now.

    An exercise with a NULL `equipment` (8 of the 584 strength rows --
    migration `0028`'s header) needs nothing and always passes; everything
    else passes iff its single `equipment` column is in the available
    set. This is a read-side filter only -- it writes nothing and never
    touches a Slot or a frozen `prescribed_set`, matching this module's
    "consulted live, never folded" scope."""
    available = available_equipment(conn)
    return [
        row for row in exercises
        if row["equipment"] is None or row["equipment"] in available
    ]


def available_exercises(
    conn: sqlite3.Connection, *, muscle: str | None = None
) -> list[sqlite3.Row]:
    """`core.training.exercises.list_live_exercises`, filtered to what this
    inventory can perform right now. Equivalent to `list_live_exercises`
    composed with `filter_available`, offered as one call since every
    caller so far wants both together."""
    return filter_available(conn, list_live_exercises(conn, muscle=muscle))
