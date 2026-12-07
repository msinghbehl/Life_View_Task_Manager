"""Slot -- one Exercise-plus-prescription line on a Card (ticket 107b;
migration `0030_training_program_session.sql`; LVTM-0032).

Split out of `core/training/programs.py` purely to keep both files under this
project's ~300-line convention -- see that module's docstring for the
freeze this whole template exists to serve. `live_slots_for_card` is the
one read `core.training.sessions.open_session` copies onto a fresh Session's
`prescribed_set` rows; nothing here is ever read back through a Session
once it has opened.

## `increment` -- ticket 108's follow-up (migration `0033_slot_increment
.sql`)

Nullable, per-Slot override of the equipment-class load step
`core.training.progression_rule` otherwise falls back to. `NULL` (the default)
means "no override"; a non-NULL value is a scaled integer (LVTM-0007: 5
lb is `50`) and takes precedence over the equipment lookup, including for
`machine`/`cable`/`kettlebells` Slots that would otherwise have no load
path at all. `_validate_increment` mirrors `_validate_prescription`'s own
`isinstance(x, bool)`-before-`isinstance(x, int)` guard -- migration
`0033`'s header explains why the DB column itself carries no `CHECK`
(SQLite's INTEGER affinity stores a non-integral float without
complaint, and a bool satisfies a bare `> 0` CHECK identically to the int
it's secretly equal to), so this Python guard is the only line of
defense, not a redundant one layered on top of a DB-level check.

⚠️ No wall-clock calls anywhere in this module.
"""
from __future__ import annotations

import sqlite3

from core.training.exercises import get_exercise_or_raise, require_kind
from core.training.programs import get_live_card_or_raise
from core.training.slot_rules import refuse_emptying_card, refuse_second_live_slot


class _Unset:
    """Same sentinel idiom as `core.training.programs._Unset` (L2): distinguishes
    "the caller didn't mention `increment`" from "the caller explicitly
    passed `increment=None`, meaning clear the override and fall back to
    the equipment class" -- a plain `None` default can't tell those
    apart, and ticket 108's follow-up requires both to be expressible."""

    def __repr__(self) -> str:  # pragma: no cover - debugging aid only
        return "<unset>"


_UNSET = _Unset()

# Ticket 129 (D1): the newest Session id that exists right now, `0` if none.
# Session ids are AUTOINCREMENT, so this is monotonic and tie-free.
_MAX_SESSION_ID_SQL = "(SELECT COALESCE(MAX(id), 0) FROM session)"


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
    read `core.training.sessions.open_session` copies onto a fresh Session's
    `prescribed_set` rows."""
    return conn.execute(
        "SELECT * FROM slot_live WHERE card_id = ? ORDER BY position, id",
        (card_id,),
    ).fetchall()


def _validate_position(position: int) -> None:
    """`position` must be an int, never a float (M9, LVTM-0007) -- an
    INTEGER column declaration is not a type guarantee in SQLite, exactly
    the lesson `_validate_prescription` below already encodes for the
    prescription fields. Shared with `core.training.programs.create_card` (via a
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


def _validate_increment(increment: int) -> None:
    """`increment` must be a positive int, never a bool and never a float
    (LVTM-0007) -- `None` (meaning "no override") is handled by callers
    before this is reached, mirroring `_validate_rir`'s own
    None-is-handled-by-the-caller shape in `core.training.progression_rule`."""
    if isinstance(increment, bool) or not isinstance(increment, int):
        raise ValueError(
            "increment must be an int (LVTM-0007 -- amounts are scaled integers, "
            f"never floats), got {type(increment).__name__}"
        )
    if increment <= 0:
        raise ValueError("increment must be a positive scaled int (LVTM-0007), or None to clear it")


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
    increment: int | None = None,
) -> int:
    get_live_card_or_raise(conn, card_id)
    exercise = get_exercise_or_raise(conn, exercise_id)
    if exercise["deleted_at"] is not None:
        raise ValueError(f"exercise {exercise_id} is soft-deleted -- cannot slot it")
    require_kind(exercise, "strength")
    refuse_second_live_slot(conn, card_id, exercise_id)
    _validate_prescription(target_sets, rep_lo, rep_hi, load)
    if position is not None:
        _validate_position(position)
    if increment is not None:
        _validate_increment(increment)

    if position is None:
        row = conn.execute(
            "SELECT COALESCE(MAX(position), -1) + 1 AS next_position FROM slot "
            "WHERE card_id = ? AND deleted_at IS NULL",
            (card_id,),
        ).fetchone()
        position = int(row["next_position"])

    # Ticket 129 (D1): a new Slot is a new seed -- every Session already on
    # record is history before it, never the basis of its first prescription.
    cursor = conn.execute(
        "INSERT INTO slot "
        "(card_id, exercise_id, position, target_sets, rep_lo, rep_hi, load, increment, "
        "seeded_after_session_id) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, " + _MAX_SESSION_ID_SQL + ")",
        (card_id, exercise_id, position, target_sets, rep_lo, rep_hi, load, increment),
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
    increment: int | None | _Unset = _UNSET,
    seed_floor: int | None = None,
) -> None:
    """Edit Slot plain fields, explicit per-field updates.

    `seed_floor` (ticket 129, D9; keyword-only, never exposed over HTTP) is the
    Session id the Slot re-seeds past. `None` keeps the default, the newest
    Session that exists right now (`MAX(id)`). `core.training.block_review_diff.
    apply_program_diff` passes the id just before the oldest still-open Session
    so an open Session's result still counts. It only applies to a write that
    changes the prescription, so passing it alone is refused rather than
    silently ignored.

    `increment` defaults to a sentinel, not `None` (L2, mirroring
    `core.training.programs.edit_program`'s `habit_id`): `None` is a legal value
    meaning "clear the override, fall back to the equipment class", and
    would otherwise be indistinguishable from "the caller didn't mention
    `increment` at all". Pass `increment=None` explicitly to clear it.
    """
    slot = get_live_slot_or_raise(conn, slot_id)
    if (
        all(v is None for v in (exercise_id, target_sets, rep_lo, rep_hi, load))
        and increment is _UNSET
    ):  # M10: a write that changes nothing must never answer ok (CLAUDE.md)
        raise ValueError("edit_slot requires at least one field to edit")
    if exercise_id is not None:
        exercise = get_exercise_or_raise(conn, exercise_id)
        if exercise["deleted_at"] is not None:
            raise ValueError(f"exercise {exercise_id} is soft-deleted -- cannot slot it")
        require_kind(exercise, "strength")
        refuse_second_live_slot(conn, slot["card_id"], exercise_id, slot_id=slot_id)
    if increment is not _UNSET and increment is not None:
        _validate_increment(increment)
    prescription_write = any(v is not None for v in (exercise_id, target_sets, rep_lo, rep_hi, load))
    if seed_floor is not None:
        if isinstance(seed_floor, bool) or not isinstance(seed_floor, int):
            raise ValueError(
                f"seed_floor must be an int session id, got {type(seed_floor).__name__}"
            )
        if not prescription_write:
            raise ValueError("seed_floor only applies to an edit that changes the prescription")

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
    if increment is not _UNSET:
        conn.execute("UPDATE slot SET increment = ? WHERE id = ?", (increment, slot_id))
    # Ticket 129 (D1): a hand edit to the prescription re-seeds the Slot past
    # every Session that exists right now, so the edit wins over history. An
    # increment-only edit is not a new prescription and does not re-seed.
    if prescription_write:
        if seed_floor is None:
            conn.execute(
                "UPDATE slot SET seeded_after_session_id = " + _MAX_SESSION_ID_SQL + " WHERE id = ?",
                (slot_id,),
            )
        else:
            conn.execute(
                "UPDATE slot SET seeded_after_session_id = ? WHERE id = ?", (seed_floor, slot_id)
            )
    if (
        any(v is not None for v in (exercise_id, target_sets, rep_lo, rep_hi, load))
        or increment is not _UNSET
    ):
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
    freeze test in `tests/test_sessions.py` asserts it directly. A Card's
    last live Slot stays (ticket 153 D6, `core.training.slot_rules`)."""
    slot = get_live_slot_or_raise(conn, slot_id)
    refuse_emptying_card(conn, slot["card_id"])
    conn.execute(
        "UPDATE slot SET deleted_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
        (slot_id,),
    )
    conn.commit()
