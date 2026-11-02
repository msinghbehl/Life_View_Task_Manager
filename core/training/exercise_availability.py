"""Per-exercise "not available at my gym" (ticket 123; migration 0038).

A finer grain than `core.training.equipment` (which stays, and still drives ticket
110's swap suggestion). This is a live planning aid: the user flags an
exercise, reads the list back, and a human decides what to swap. Nothing
here edits a Slot, a Program or a Session (LVTM-0032: a Session froze its
prescription; LVTM-0035: the band audits and never generates).

Not versioned -- no closed-period fold reads it (LVTM-0024's test; see the
migration header).
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.training.exercises import get_exercise_or_raise


def is_unavailable(conn: sqlite3.Connection, exercise_id: int) -> bool:
    return conn.execute(
        "SELECT 1 FROM exercise_unavailable WHERE exercise_id = ?", (exercise_id,)
    ).fetchone() is not None


def mark_unavailable(
    conn: sqlite3.Connection, exercise_id: int, *, today: date, note: str | None = None
) -> bool:
    """Flag an exercise. Returns True iff something changed; marking an
    already-flagged exercise (same note) returns False and writes nothing,
    never a duplicate row. A different `note` on an already-flagged
    exercise updates the note (and keeps the original `noted_on`).
    Raises ValueError for an unknown exercise or a non-string note."""
    get_exercise_or_raise(conn, exercise_id)
    if note is not None and not isinstance(note, str):
        raise ValueError("note must be text")
    note = (note or "").strip() or None
    row = conn.execute(
        "SELECT note FROM exercise_unavailable WHERE exercise_id = ?", (exercise_id,)
    ).fetchone()
    if row is None:
        conn.execute(
            "INSERT INTO exercise_unavailable (exercise_id, noted_on, note) VALUES (?, ?, ?)",
            (exercise_id, today.isoformat(), note),
        )
    elif note is not None and note != row["note"]:
        conn.execute(
            "UPDATE exercise_unavailable SET note = ? WHERE exercise_id = ?", (note, exercise_id)
        )
    else:
        return False
    conn.commit()
    return True


def mark_available(conn: sqlite3.Connection, exercise_id: int) -> bool:
    """Un-flag an exercise. Returns True iff a row was removed; False if it
    was not flagged. Raises ValueError for an unknown exercise."""
    get_exercise_or_raise(conn, exercise_id)
    cur = conn.execute("DELETE FROM exercise_unavailable WHERE exercise_id = ?", (exercise_id,))
    conn.commit()
    return cur.rowcount > 0


def list_unavailable(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Every flagged exercise: id, name, equipment, noted_on, note --
    oldest flag first, so the list reads in the order the user found them."""
    return conn.execute(
        """
        SELECT u.exercise_id, e.name, e.equipment, u.noted_on, u.note
        FROM exercise_unavailable u JOIN exercise e ON e.id = u.exercise_id
        ORDER BY u.noted_on, u.id
        """
    ).fetchall()
