"""`program.active`'s Version side-table (LVTM-0024; migration
`0031_training_program_fixes.sql`; fix-pass finding H3).

Split out of `core/training/programs.py` purely to keep both files under this
project's ~300-line convention -- mirroring `core/training/slots.py`'s own split
off `core/training/programs.py`, not an ownership boundary. `core.training.programs
.create_program`/`edit_program` are this module's only callers;
`core.training.programs`'s own docstring carries the full "why a Version table"
argument (mirrored in migration `0031`'s header), summarized here only
as much as this module's functions need:

Ticket 109's Completeness formula reads whether a Program was active on
the day a linked Habit's period closed, which puts `active` on
LVTM-0024's list ("does `mark(day) = satisfied/required` read this
field?") even though no fold in 107b reads it yet. A plain mutable
column would silently rewrite history the moment a Program is
deactivated -- exactly the `Habit.state`/`Allowance.active`/
`Task.due_date` failure mode CLAUDE.md names.

⚠️ No wall-clock calls anywhere in this module -- `supersede_active`
takes `today` as an explicit `date` parameter and lands on
`next_day_boundary(today)`, never on the wall clock's own idea of "now".
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.versions import next_day_boundary, resolve_as_of


def active_versions_for(conn: sqlite3.Connection, program_id: int) -> list[sqlite3.Row]:
    """Every `active` Version ever recorded for this Program, oldest
    first. Always at least one row once `core.training.programs.create_program`
    has run -- unlike a Task's due date, a Program's `active` flag
    always has a real value from the moment it exists."""
    rows = conn.execute(
        "SELECT * FROM program_active_version WHERE program_id = ? ORDER BY effective_from, id",
        (program_id,),
    ).fetchall()
    if not rows:
        raise ValueError(f"program {program_id} has no active version")
    return rows


def resolve_active_as_of(conn: sqlite3.Connection, program_id: int, as_of: date) -> bool:
    """Whether `program_id` was active on `as_of`, resolved through
    `program_active_version` via `core.versions.resolve_as_of` -- never
    through the plain `program.active` column, which is a denormalized
    convenience only (see `core.training.programs`'s docstring). The choke point
    any future closed-period fold (ticket 109) must call instead of
    reading `program.active` directly.

    `resolve_as_of` is handed `active_versions_for`'s own
    `ORDER BY effective_from, id` rows unchanged, so a same-day
    double-Supersede ties toward whichever version was written LAST --
    `resolve_as_of`'s own documented (and previously wrong-shipped)
    tiebreak."""
    versions = active_versions_for(conn, program_id)
    version = resolve_as_of(versions, as_of)
    return bool(version["active"])


def supersede_active(conn: sqlite3.Connection, program_id: int, today: date, active: bool) -> None:
    """Append a new `active` Version -- the ordinary edit (LVTM-0025's
    default). Lands at `next_day_boundary(today)`, never today itself:
    flipping a Program inactive at 3pm must not retroactively change how
    today itself already graded once ticket 109's fold exists.

    Also syncs the plain `program.active` column immediately (not at
    `effective_from`), matching `core.task_due_dates
    ._sync_current_columns`'s own reasoning -- a live "is this Program
    active right now" read must see the edit the instant it's made, not
    wait for the fold's own boundary."""
    # Imported here, not at module scope, to avoid a cross-module import
    # cycle: core.training.programs imports this module for `supersede_active`.
    from core.training.programs import get_live_program_or_raise

    get_live_program_or_raise(conn, program_id)
    effective_from = next_day_boundary(today)
    conn.execute(
        "INSERT INTO program_active_version (program_id, active, effective_from) "
        "VALUES (?, ?, ?)",
        (program_id, 1 if active else 0, effective_from.isoformat()),
    )
    conn.execute("UPDATE program SET active = ? WHERE id = ?", (1 if active else 0, program_id))
    conn.commit()
