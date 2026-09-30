"""Slot -- one Exercise-plus-prescription line on a Card (ticket 107b;
migration `0030_training_program_session.sql`; LVTM-0032).

Split out of `core/programs.py` purely to keep both files under this
project's ~300-line convention -- see that module's docstring for the
freeze this whole template exists to serve. `live_slots_for_card` is the
one read `core.sessions.open_session` copies onto a fresh Session's
`prescribed_set` rows; nothing here is ever read back through a Session
once it has opened.

⚠️ No wall-clock calls anywhere in this module.
"""
from __future__ import annotations

import sqlite3

from core.exercises import get_exercise_or_raise
from core.programs import get_live_card_or_raise


def get_slot(conn: sqlite3.Connection, slot_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM slot WHERE id = ?", (slot_id,)).fetchone()


def get_slot_or_raise(conn: sqlite3.Connection, slot_id: int) -> sqlite3.Row:
    row = get_slot(conn, slot_id)
    if row is None:
        raise ValueError(f"slot id={slot_id} does not exist")
    return row


def get_live_slot_or_raise(conn: sqlite3.Connection, slot_id: int) -> sqlite3.Row:
    row = get_slot_or_raise(conn, slot_id)
    if row["deleted_at"] is not None:
        raise ValueError(f"slot {slot_id} is soft-deleted -- cannot write against it")
    return row


def live_slots_for_card(conn: sqlite3.Connection, card_id: int) -> list[sqlite3.Row]:
    """Every live Slot for `card_id`, in prescribed order. This is the one
    read `core.sessions.open_session` copies onto a fresh Session's
    `prescribed_set` rows."""
    return conn.execute(
        "SELECT * FROM slot_live WHERE card_id = ? ORDER BY position, id",
        (card_id,),
    ).fetchall()


def _validate_position(position: int) -> None:
    """`position` must be an int, never a float (M9, LVTM-0007) -- an
    INTEGER column declaration is not a type guarantee in SQLite, exactly
    the lesson `_validate_prescription` below already encodes for the
    prescription fields. Shared with `core.programs.create_card` (via a
    deferred import there, to avoid a cross-module cycle) since a Card's
    `position` needs the identical guard."""
    if isinstance(position, bool) or not isinstance(position, int):
        raise ValueError(
            "position must be an int (LVTM-0007 -- amounts are scaled integers, "
            f"never floats), got {type(position).__name__}"
        )


def _validate_prescription(target_sets: int, rep_lo: int, rep_hi: int, load: int) -> None:
    for label, value in (
        ("target_sets", target_sets),
        ("rep_lo", rep_lo),
        ("rep_hi", rep_hi),
        ("load", load),
    ):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(
                f"{label} must be an int (LVTM-0007 -- amounts are scaled integers, "
                f"never floats), got {type(value).__name__}"
            )
    if target_sets <= 0:
        raise ValueError("target_sets must be positive")
    if rep_lo <= 0:
        raise ValueError("rep_lo must be positive")
    if rep_hi < rep_lo:
        raise ValueError("rep_hi must be >= rep_lo")
    if load < 0:
        raise ValueError("load must be a non-negative scaled int (LVTM-0007)")


def create_slot(
    conn: sqlite3.Connection,
    card_id: int,
    exercise_id: int,
    target_sets: int,
    rep_lo: int,
    rep_hi: int,
    load: int,
    *,
    position: int | None = None,
) -> int:
    get_live_card_or_raise(conn, card_id)
    exercise = get_exercise_or_raise(conn, exercise_id)
    if exercise["deleted_at"] is not None:
        raise ValueError(f"exercise {exercise_id} is soft-deleted -- cannot slot it")
    _validate_prescription(target_sets, rep_lo, rep_hi, load)
    if position is not None:
        _validate_position(position)

    if position is None:
        row = conn.execute(
            "SELECT COALESCE(MAX(position), -1) + 1 AS next_position FROM slot "
            "WHERE card_id = ? AND deleted_at IS NULL",
            (card_id,),
        ).fetchone()
        position = int(row["next_position"])

    cursor = conn.execute(
        "INSERT INTO slot (card_id, exercise_id, position, target_sets, rep_lo, rep_hi, load) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (card_id, exercise_id, position, target_sets, rep_lo, rep_hi, load),
    )
    slot_id = cursor.lastrowid
    if slot_id is None:
        raise RuntimeError("INSERT into slot did not produce a row id")
    conn.commit()
    return slot_id


def edit_slot(
    conn: sqlite3.Connection,
    slot_id: int,
    *,
    exercise_id: int | None = None,
    target_sets: int | None = None,
    rep_lo: int | None = None,
    rep_hi: int | None = None,
    load: int | None = None,
) -> None:
    slot = get_live_slot_or_raise(conn, slot_id)
    if all(
        v is None for v in (exercise_id, target_sets, rep_lo, rep_hi, load)
    ):  # M10: a write that changes nothing must never answer ok (CLAUDE.md)
        raise ValueError("edit_slot requires at least one field to edit")
    if exercise_id is not None:
        exercise = get_exercise_or_raise(conn, exercise_id)
        if exercise["deleted_at"] is not None:
            raise ValueError(f"exercise {exercise_id} is soft-deleted -- cannot slot it")

    resulting_target_sets = target_sets if target_sets is not None else int(slot["target_sets"])
    resulting_rep_lo = rep_lo if rep_lo is not None else int(slot["rep_lo"])
    resulting_rep_hi = rep_hi if rep_hi is not None else int(slot["rep_hi"])
    resulting_load = load if load is not None else int(slot["load"])
    _validate_prescription(
        resulting_target_sets, resulting_rep_lo, resulting_rep_hi, resulting_load
    )

    if exercise_id is not None:
        conn.execute("UPDATE slot SET exercise_id = ? WHERE id = ?", (exercise_id, slot_id))
    if target_sets is not None:
        conn.execute("UPDATE slot SET target_sets = ? WHERE id = ?", (target_sets, slot_id))
    if rep_lo is not None:
        conn.execute("UPDATE slot SET rep_lo = ? WHERE id = ?", (rep_lo, slot_id))
    if rep_hi is not None:
        conn.execute("UPDATE slot SET rep_hi = ? WHERE id = ?", (rep_hi, slot_id))
    if load is not None:
        conn.execute("UPDATE slot SET load = ? WHERE id = ?", (load, slot_id))
    if any(v is not None for v in (exercise_id, target_sets, rep_lo, rep_hi, load)):
        conn.commit()


def reorder_slots(conn: sqlite3.Connection, card_id: int, ordered_slot_ids: list[int]) -> None:
    get_live_card_or_raise(conn, card_id)
    live_ids = {row["id"] for row in live_slots_for_card(conn, card_id)}
    if set(ordered_slot_ids) != live_ids or len(ordered_slot_ids) != len(live_ids):
        raise ValueError(
            "reorder_slots requires exactly the card's current live slot ids, "
            f"got {sorted(ordered_slot_ids)}, expected {sorted(live_ids)}"
        )
    for index, slot_id in enumerate(ordered_slot_ids):
        conn.execute("UPDATE slot SET position = ? WHERE id = ?", (index, slot_id))
    conn.commit()


def delete_slot(conn: sqlite3.Connection, slot_id: int) -> None:
    """Soft-delete a Slot. Never reaches any `prescribed_set` a past
    Session already froze -- that is LVTM-0032's entire point, and the
    freeze test in `tests/test_sessions.py` asserts it directly."""
    get_live_slot_or_raise(conn, slot_id)
    conn.execute(
        "UPDATE slot SET deleted_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
        (slot_id,),
    )
    conn.commit()
