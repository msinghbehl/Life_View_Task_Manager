"""Program / Card -- the mutable workout template's top two levels
(ticket 107b; migration `0030_training_program_session.sql`; LVTM-0032).

A Program is a ring of Cards, each holding an ordered list of Slots (see
`core/training/slots.py`, split out separately to keep both files under this
project's ~300-line convention). This whole template is **freely
mutable** -- that is LVTM-0032's entire payoff: editing a Card or Slot
here can never rewrite a past Session's history, because
`core.training.sessions.open_session` copies a Card's live Slots onto the
Session's own `prescribed_set` rows the moment it opens, and nothing
ever reads a Session's targets back through this module (see
`core/training/session_log.py`).

`live_cards_for_program` is the one read `core.training.ring.next_card` and
`core.training.sessions.open_session` both import from here rather than
re-querying `card_live` themselves.

⚠️ No wall-clock calls anywhere in this module -- the `strftime(...)`
defaults used for `deleted_at`/`program_active_version.effective_from`
(the establishing version only, at creation time) are all SQL-side
`'now'`, exactly like every other entity module in this codebase
(`core.training.exercises`, `core.habits`). `supersede_active`'s own
`next_day_boundary`, by contrast, takes `today` as an explicit `date`
parameter, matching `core.habits.supersede_schedule` -- a Supersede
must never land on the wall clock's own idea of "now".

## `program.active` -- version-backed since migration `0031` (H3)

`active` is now on LVTM-0024's list (ticket 109's Completeness reads it)
even though no fold in 107b does yet -- see migration `0031`'s header and
`core/training/program_active.py` (split out for the same ~300-line reason) for
the full argument. The column stays here for cheap live reads but is a
synced denormalized value, never authoritative: `create_program` below
establishes the first `program_active_version` row directly;
`core.training.program_active.supersede_active`/`.resolve_active_as_of` own every
later write and the one read a fold may use, mirroring
`core.task_due_dates.resolve_due_date_as_of`.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.areas import validate_area_id
from core.habits import get_live_habit_or_raise
from core.training.program_active import supersede_active

class _Unset:
    """L2's sentinel type: distinguishes "the caller didn't supply
    `habit_id`" from "the caller supplied `habit_id=None`, meaning clear
    the link" -- a plain `None` default can't tell those apart."""

    def __repr__(self) -> str:  # pragma: no cover - debugging aid only
        return "<unset>"


_UNSET = _Unset()

# ---------------------------------------------------------------------------
# Program
# ---------------------------------------------------------------------------


def get_program(conn: sqlite3.Connection, program_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM program WHERE id = ?", (program_id,)).fetchone()


def get_program_or_raise(conn: sqlite3.Connection, program_id: int) -> sqlite3.Row:
    row = get_program(conn, program_id)
    if row is None:
        raise ValueError(f"program id={program_id} does not exist")
    return row


def get_live_program_or_raise(conn: sqlite3.Connection, program_id: int) -> sqlite3.Row:
    row = get_program_or_raise(conn, program_id)
    if row["deleted_at"] is not None:
        raise ValueError(f"program {program_id} is soft-deleted -- cannot write against it")
    return row


def create_program(
    conn: sqlite3.Connection,
    area_id: int,
    name: str,
    *,
    today: date,
    habit_id: int | None = None,
    active: bool = True,
) -> int:
    name = name.strip()
    if not name:
        raise ValueError("Program name must not be empty")
    validate_area_id(conn, area_id)
    if habit_id is not None:
        get_live_habit_or_raise(conn, habit_id)

    cursor = conn.execute(
        "INSERT INTO program (area_id, habit_id, name, active) VALUES (?, ?, ?, ?)",
        (area_id, habit_id, name, 1 if active else 0),
    )
    program_id = cursor.lastrowid
    if program_id is None:
        raise RuntimeError("INSERT into program did not produce a row id")

    # ESTABLISHMENT, not a Supersede (migration `0031`): it lands on the
    # Program's own creation date, never `next_day_boundary`, because a
    # Program is active from the moment it exists.
    #
    # ⚠️ `today` is INJECTED -- never `strftime('now')`, which is **UTC**
    # while every boundary here is `America/Los_Angeles` (LVTM-0008). A
    # reproduced bug; see `tests/test_program_active.py`'s establishment class.
    conn.execute(
        "INSERT INTO program_active_version (program_id, active, effective_from) "
        "VALUES (?, ?, ?)",
        (program_id, 1 if active else 0, today.isoformat()),
    )
    conn.commit()
    return program_id


def edit_program(
    conn: sqlite3.Connection,
    program_id: int,
    *,
    name: str | None = None,
    area_id: int | None = None,
    habit_id: int | None | _Unset = _UNSET,
    active: bool | None = None,
    today: date | None = None,
) -> None:
    """Edit Program plain fields. Explicit per-field updates, matching the
    idiom `core.goals_edit.edit_goal`/`core.habits_edit` already use.

    `habit_id` defaults to a sentinel, not `None` (L2): `None` is a legal
    value meaning "clear the link back to no Habit", and would otherwise
    be indistinguishable from "the caller didn't mention `habit_id` at
    all". Pass `habit_id=None` explicitly to clear it.

    Editing `active` requires an explicit `today` (M10/H3): it is no
    longer a plain column write, it is a Supersede of
    `program_active_version`, and a Supersede's boundary can never be the
    wall clock's own idea of "now" -- see `supersede_active`.

    ⚠️ **Refuses an edit that would write nothing** (M10, CLAUDE.md: "a
    write that changes nothing must never answer ok"). Every argument
    left at its default is a true no-op here -- there is no ambiguous
    field this whitelist could confuse with a different entity's column,
    so an all-defaults call is refused outright rather than silently
    succeeding.
    """
    get_live_program_or_raise(conn, program_id)
    if name is None and area_id is None and habit_id is _UNSET and active is None:
        raise ValueError("edit_program requires at least one field to edit")

    if name is not None:
        if not (name := name.strip()):
            raise ValueError("Program name must not be empty")
    if area_id is not None:
        validate_area_id(conn, area_id)
    if habit_id is not _UNSET and habit_id is not None:
        get_live_habit_or_raise(conn, habit_id)
    if active is not None and today is None:
        raise ValueError("editing `active` requires an explicit `today` (LVTM-0025 Supersede)")

    if name is not None:
        conn.execute("UPDATE program SET name = ? WHERE id = ?", (name, program_id))
    if area_id is not None:
        conn.execute("UPDATE program SET area_id = ? WHERE id = ?", (area_id, program_id))
    if habit_id is not _UNSET:
        conn.execute("UPDATE program SET habit_id = ? WHERE id = ?", (habit_id, program_id))
    if any(v is not None for v in (name, area_id)) or habit_id is not _UNSET:
        conn.commit()
    if active is not None:
        assert today is not None  # guarded above
        supersede_active(conn, program_id, today, active)


def delete_program(conn: sqlite3.Connection, program_id: int) -> None:
    """Soft-delete a Program (LVTM-0002). Does not cascade to its Cards or
    Slots -- they simply stop being reachable through a live Program; a
    Session already opened against this Program keeps its own frozen
    `prescribed_set` rows regardless."""
    get_live_program_or_raise(conn, program_id)
    conn.execute(
        "UPDATE program SET deleted_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
        (program_id,),
    )
    conn.commit()


# ---------------------------------------------------------------------------
# Card
# ---------------------------------------------------------------------------


def get_card(conn: sqlite3.Connection, card_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM card WHERE id = ?", (card_id,)).fetchone()


def get_card_or_raise(conn: sqlite3.Connection, card_id: int) -> sqlite3.Row:
    row = get_card(conn, card_id)
    if row is None:
        raise ValueError(f"card id={card_id} does not exist")
    return row


def get_live_card_or_raise(conn: sqlite3.Connection, card_id: int) -> sqlite3.Row:
    row = get_card_or_raise(conn, card_id)
    if row["deleted_at"] is not None:
        raise ValueError(f"card {card_id} is soft-deleted -- cannot write against it")
    return row


def live_cards_for_program(conn: sqlite3.Connection, program_id: int) -> list[sqlite3.Row]:
    """Every live Card for `program_id`, in ring order. `core.training.ring
    .next_card` and `core.training.sessions.open_session` both read this instead
    of querying `card_live` themselves."""
    return conn.execute(
        "SELECT * FROM card_live WHERE program_id = ? ORDER BY position, id",
        (program_id,),
    ).fetchall()


def create_card(
    conn: sqlite3.Connection, program_id: int, name: str, *, position: int | None = None
) -> int:
    # Imported here, not at module scope, to avoid a cross-module import
    # cycle: core.training.slots imports this module for `get_live_card_or_raise`.
    from core.training.slots import _validate_position

    get_live_program_or_raise(conn, program_id)
    name = name.strip()
    if not name:
        raise ValueError("Card name must not be empty")
    if position is not None:
        _validate_position(position)

    if position is None:
        row = conn.execute(
            "SELECT COALESCE(MAX(position), -1) + 1 AS next_position FROM card "
            "WHERE program_id = ? AND deleted_at IS NULL",
            (program_id,),
        ).fetchone()
        position = int(row["next_position"])

    cursor = conn.execute(
        "INSERT INTO card (program_id, name, position) VALUES (?, ?, ?)",
        (program_id, name, position),
    )
    card_id = cursor.lastrowid
    if card_id is None:
        raise RuntimeError("INSERT into card did not produce a row id")
    conn.commit()
    return card_id


def edit_card(conn: sqlite3.Connection, card_id: int, *, name: str | None = None) -> None:
    """Edit Card plain fields. ⚠️ **Refuses an edit that would write
    nothing** (M10, CLAUDE.md: "a write that changes nothing must never
    answer ok") -- `name` is the only editable field here, so `name=None`
    (the default) has nothing else to fall back on."""
    get_live_card_or_raise(conn, card_id)
    if name is None:
        raise ValueError("edit_card requires at least one field to edit")
    if not (name := name.strip()):
        raise ValueError("Card name must not be empty")
    conn.execute("UPDATE card SET name = ? WHERE id = ?", (name, card_id))
    conn.commit()


def reorder_cards(conn: sqlite3.Connection, program_id: int, ordered_card_ids: list[int]) -> None:
    """Rewrite every live Card's `position` for `program_id` to match
    `ordered_card_ids`'s order (0-indexed). Must name exactly the current
    live set of Card ids -- partial reorders are refused rather than
    silently leaving the untouched ones in an inconsistent order."""
    get_live_program_or_raise(conn, program_id)
    live_ids = {row["id"] for row in live_cards_for_program(conn, program_id)}
    if set(ordered_card_ids) != live_ids or len(ordered_card_ids) != len(live_ids):
        raise ValueError(
            "reorder_cards requires exactly the program's current live card ids, "
            f"got {sorted(ordered_card_ids)}, expected {sorted(live_ids)}"
        )
    for index, card_id in enumerate(ordered_card_ids):
        conn.execute("UPDATE card SET position = ? WHERE id = ?", (index, card_id))
    conn.commit()


def delete_card(conn: sqlite3.Connection, card_id: int) -> None:
    """Soft-delete a Card. Does not cascade to its Slots; they simply stop
    being reachable through a live Card. A Session already opened against
    this Card keeps its own frozen `prescribed_set` rows regardless
    (LVTM-0032) -- see migration `0030`'s header."""
    get_live_card_or_raise(conn, card_id)
    conn.execute(
        "UPDATE card SET deleted_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
        (card_id,),
    )
    conn.commit()
