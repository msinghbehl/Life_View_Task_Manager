"""Cardio Slot -- a cardio Exercise with a minutes range and a Zone on a Card
(ticket 175 D5; migration `0049_cardio.sql`; LVTM-0043).

The twin of `core.training.slots`, in its own table so no strength fold can
read it. Cardio Slots have their own position space on a Card and render
after its strength Slots. `increment` is whole minutes: `None` means the
default of 5 and `0` is an interval Slot that never grows.

The seed (ticket 129's rule, on its own column): a hand edit of the
exercise, the range or the Zone re-seeds past every Session that exists now;
an increment-only or notes-only edit does not.

A Card may hold only cardio (ticket 177 D4), so deleting a cardio Slot is
refused when it is the Card's last live Slot of either kind.

`freeze_cardio_slots` is the one read `core.training.sessions.open_session`
copies onto `prescribed_bout`; nothing reads a Session's cardio back
through `cardio_slot` after that.

⚠️ No wall-clock calls in this module.
"""
from __future__ import annotations

import sqlite3

from core.training.cardio_progression import next_cardio_prescription
from core.training.exercises import get_exercise_or_raise, require_kind
from core.training.programs import get_live_card_or_raise
from core.training.slot_rules import SlotConflict, refuse_emptying_card
from core.training.slots import _UNSET, _Unset, _validate_position

_MAX_SESSION_ID_SQL = "(SELECT COALESCE(MAX(id), 0) FROM session)"
# The seed rule: an edit of any of these re-seeds past every Session now.
RESEEDS = ("exercise_id", "min_lo", "min_hi", "zone")


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_range(min_lo: object, min_hi: object, zone: object) -> None:
    for label, value in (("min_lo", min_lo), ("min_hi", min_hi), ("zone", zone)):
        if not _is_int(value):
            raise ValueError(f"{label} must be an int (whole minutes, a Zone), got {value!r}")
    if min_lo <= 0:  # type: ignore[operator]
        raise ValueError("min_lo must be positive")
    if min_hi < min_lo:  # type: ignore[operator]
        raise ValueError("min_hi must be >= min_lo")
    if not 1 <= zone <= 5:  # type: ignore[operator]
        raise ValueError("zone must be 1 to 5")


def _validate_extras(increment: object, notes: object) -> None:
    if increment is not None and (not _is_int(increment) or increment < 0):  # type: ignore[operator]
        raise ValueError(f"increment must be a whole number of minutes >= 0, got {increment!r}")
    if notes is not None and not isinstance(notes, str):
        raise ValueError(f"notes must be text, got {type(notes).__name__}")


def _require_live_cardio(conn: sqlite3.Connection, exercise_id: int) -> None:
    exercise = get_exercise_or_raise(conn, exercise_id)
    if exercise["deleted_at"] is not None:
        raise ValueError(f"exercise {exercise_id} is soft-deleted -- cannot slot it")
    require_kind(exercise, "cardio")


def _refuse_second(
    conn: sqlite3.Connection, card_id: int, exercise_id: int, slot_id: int | None = None
) -> None:
    clash = conn.execute(
        "SELECT id FROM cardio_slot_live WHERE card_id = ? AND exercise_id = ? AND id IS NOT ?",
        (card_id, exercise_id, slot_id),
    ).fetchone()
    if clash is not None:
        raise SlotConflict(
            f"card {card_id} already has a live cardio slot ({clash['id']}) "
            f"for exercise {exercise_id}"
        )


def live_cardio_slots_for_card(conn: sqlite3.Connection, card_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM cardio_slot_live WHERE card_id = ? ORDER BY position, id", (card_id,)
    ).fetchall()


def get_live_cardio_slot_or_raise(conn: sqlite3.Connection, slot_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM cardio_slot WHERE id = ?", (slot_id,)).fetchone()
    if row is None:
        raise ValueError(f"cardio slot id={slot_id} does not exist")
    if row["deleted_at"] is not None:
        raise ValueError(f"cardio slot {slot_id} is soft-deleted -- cannot write against it")
    return row


def create_cardio_slot(
    conn: sqlite3.Connection,
    card_id: int,
    exercise_id: int,
    min_lo: int,
    min_hi: int,
    zone: int,
    *,
    increment: int | None = None,
    notes: str | None = None,
    position: int | None = None,
) -> int:
    get_live_card_or_raise(conn, card_id)
    _require_live_cardio(conn, exercise_id)
    _refuse_second(conn, card_id, exercise_id)
    _validate_range(min_lo, min_hi, zone)
    _validate_extras(increment, notes)
    if position is None:
        position = int(conn.execute(
            "SELECT COALESCE(MAX(position), -1) + 1 FROM cardio_slot_live WHERE card_id = ?",
            (card_id,),
        ).fetchone()[0])
    _validate_position(position)
    slot_id = conn.execute(
        "INSERT INTO cardio_slot (card_id, exercise_id, position, min_lo, min_hi, zone, "
        "increment, notes, seeded_after_session_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, "
        + _MAX_SESSION_ID_SQL + ")",
        (card_id, exercise_id, position, min_lo, min_hi, zone, increment, notes),
    ).lastrowid
    if slot_id is None:
        raise RuntimeError("INSERT into cardio_slot did not produce a row id")
    conn.commit()
    return slot_id


def edit_cardio_slot(
    conn: sqlite3.Connection,
    slot_id: int,
    *,
    exercise_id: int | _Unset = _UNSET,
    min_lo: int | _Unset = _UNSET,
    min_hi: int | _Unset = _UNSET,
    zone: int | _Unset = _UNSET,
    increment: int | None | _Unset = _UNSET,
    notes: str | None | _Unset = _UNSET,
) -> None:
    """Edit any of a cardio Slot's fields. Pass `increment=None` or
    `notes=None` to clear them. An edit that changes nothing is refused."""
    slot = get_live_cardio_slot_or_raise(conn, slot_id)
    asked = {
        key: value
        for key, value in (
            ("exercise_id", exercise_id), ("min_lo", min_lo), ("min_hi", min_hi),
            ("zone", zone), ("increment", increment), ("notes", notes),
        )
        if value is not _UNSET
    }
    changes = {key: value for key, value in asked.items() if slot[key] != value}
    if not changes:
        raise ValueError(f"editing cardio slot {slot_id} would change nothing")
    resulting = {**dict(slot), **changes}
    if "exercise_id" in changes:
        _require_live_cardio(conn, changes["exercise_id"])  # type: ignore[arg-type]
        _refuse_second(conn, slot["card_id"], changes["exercise_id"], slot_id)  # type: ignore[arg-type]
    _validate_range(resulting["min_lo"], resulting["min_hi"], resulting["zone"])
    _validate_extras(resulting["increment"], resulting["notes"])
    assignments = [f"{key} = ?" for key in changes]
    if any(key in changes for key in RESEEDS):
        assignments.append("seeded_after_session_id = " + _MAX_SESSION_ID_SQL)
    conn.execute(
        f"UPDATE cardio_slot SET {', '.join(assignments)} WHERE id = ?",
        (*changes.values(), slot_id),
    )
    conn.commit()


def reorder_cardio_slots(
    conn: sqlite3.Connection, card_id: int, ordered_slot_ids: list[int]
) -> None:
    get_live_card_or_raise(conn, card_id)
    live_ids = {row["id"] for row in live_cardio_slots_for_card(conn, card_id)}
    if set(ordered_slot_ids) != live_ids or len(ordered_slot_ids) != len(live_ids):
        raise ValueError(
            "reorder_cardio_slots requires exactly the card's live cardio slot ids, "
            f"got {sorted(ordered_slot_ids)}, expected {sorted(live_ids)}"
        )
    for index, slot_id in enumerate(ordered_slot_ids):
        conn.execute("UPDATE cardio_slot SET position = ? WHERE id = ?", (index, slot_id))
    conn.commit()


def delete_cardio_slot(conn: sqlite3.Connection, slot_id: int) -> None:
    """Soft-delete a cardio Slot. Never reaches a frozen `prescribed_bout`."""
    slot = get_live_cardio_slot_or_raise(conn, slot_id)
    refuse_emptying_card(conn, slot["card_id"])
    conn.execute(
        "UPDATE cardio_slot SET deleted_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
        (slot_id,),
    )
    conn.commit()


def freeze_cardio_slots(conn: sqlite3.Connection, session_id: int, card_id: int) -> None:
    """Copy the Card's live cardio Slots onto `prescribed_bout` at the range
    the progression fold opens them at (ticket 177 D2): the Slot's own values
    until a finished Session follows its seed. Does not commit: `open_session`
    commits the whole freeze at once."""
    for slot in live_cardio_slots_for_card(conn, card_id):
        opens_at = next_cardio_prescription(conn, slot)
        _validate_range(opens_at["min_lo"], opens_at["min_hi"], opens_at["zone"])
        conn.execute(
            "INSERT INTO prescribed_bout (session_id, exercise_id, position, min_lo, min_hi, "
            "zone, notes) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (session_id, slot["exercise_id"], slot["position"], opens_at["min_lo"],
             opens_at["min_hi"], opens_at["zone"], slot["notes"]),
        )
