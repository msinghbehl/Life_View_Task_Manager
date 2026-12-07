"""`swap_exercise` -- swap a Session's exercise, for good or just this
Session (tickets 150, 152).

```
swap_exercise(session, prescribed_set, new_exercise, for_good):
    prescribed_set.exercise_id = new, .load = 0         (this Session did it)
    for_good:
        slot  = the live Slot of (session.card_id, prescribed_set.exercise_id)
        slot.exercise_id = new, slot.load = 0, slot.increment = NULL
        slot.seeded_after_session_id = session.id - 1   (150 D3, below)
    finished Session -> on_correction                   (LVTM-0025)
```

Logged sets hang off `prescribed_set`, so they move with it unchanged: a
swap relabels what was lifted, a Correction (*the past was different*). For
good, they become the new Slot's history. Just this Session, they leave the
old Slot's history, which then reads the Session before.

The old exercise's weight and jump size do not transfer, so the Slot starts
over at "pick your weight" (load 0) and calibrates (ticket 139). This
Session's frozen load is zeroed too: with no set lifted, calibration settles
on a Session's own prescribed load, so the old exercise's weight would
otherwise open the next Session.

⚠️ **150 D3: the re-seed floor keeps this Session.** A prescription write
re-seeds a Slot past every Session that exists (`edit_slot`'s default,
ticket 129), which would make the Slot ignore the very Session the swap was
made on, and the sets logged on it would never reach the next prescription.
The floor is the id just before this Session, so this Session and nothing
older counts. History stays per `(card_id, exercise_id)`: another Card that
already does the new exercise keeps its own.

On a finished Session either scope routes `on_correction`. On an open one
nothing has closed, so nothing re-folds.

⚠️ Refuses, writing nothing: a `for_good` that is not a bool (the scope is
never defaulted), a soft-deleted or unknown exercise, the exercise it already
is, a Session that already has the new exercise (two blocks of one exercise
would merge their history), and, for good, a Card that already has a live
Slot for it. `SwapConflict` marks the refusals that are about the state of
the Program or the log rather than the request (HTTP 409).

⚠️ No wall-clock calls: `today` is a required parameter.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.repair_hooks import on_correction
from core.training.exercises import get_exercise_or_raise, require_kind
from core.training.session_log import _get_prescribed_set_or_raise, _require_live_session
from core.training.slots import edit_slot


class SwapConflict(ValueError):
    """The swap collides with what is already in the Session or on the Card."""


def _require_id(label: str, value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} must be an int id, got {type(value).__name__}")
    return value


def _exercise_name(conn: sqlite3.Connection, exercise_id: int) -> str:
    return get_exercise_or_raise(conn, exercise_id)["name"]


def _backing_slot(conn: sqlite3.Connection, card_id: int, exercise_id: int) -> sqlite3.Row:
    rows = conn.execute(
        "SELECT * FROM slot_live WHERE card_id = ? AND exercise_id = ?", (card_id, exercise_id)
    ).fetchall()
    if len(rows) != 1:
        raise SwapConflict(
            f"{len(rows)} live Slots on this Card do {_exercise_name(conn, exercise_id)}; "
            "a swap needs exactly one"
        )
    return rows[0]


def _for_good_slot(
    conn: sqlite3.Connection, card_id: int, old_exercise_id: int, exercise: sqlite3.Row
) -> sqlite3.Row:
    slot = _backing_slot(conn, card_id, old_exercise_id)
    if conn.execute(
        "SELECT 1 FROM slot_live WHERE card_id = ? AND exercise_id = ?", (card_id, exercise["id"])
    ).fetchone():
        raise SwapConflict(f"this Card already has {exercise['name']}")
    return slot


def swap_exercise(
    conn: sqlite3.Connection,
    session_id: int,
    prescribed_set_id: object,
    exercise_id: object,
    *,
    for_good: object,
    today: date,
) -> int | None:
    """Swap the exercise of `prescribed_set_id` to `exercise_id`, and the
    Slot behind it too when `for_good`. Returns the Slot's id, or `None` when
    just this Session changed."""
    prescribed_set_id = _require_id("prescribed_set_id", prescribed_set_id)
    exercise_id = _require_id("exercise_id", exercise_id)
    if not isinstance(for_good, bool):
        raise ValueError(f"for_good must be true or false, got {for_good!r}")
    session = _require_live_session(conn, session_id)
    prescribed = _get_prescribed_set_or_raise(conn, session_id, prescribed_set_id)
    old_exercise_id = prescribed["exercise_id"]

    exercise = get_exercise_or_raise(conn, exercise_id)
    if exercise["deleted_at"] is not None:
        raise ValueError(f"{exercise['name']} is retired -- pick another exercise")
    require_kind(exercise, "strength")
    if exercise_id == old_exercise_id:
        raise ValueError(f"this set is already {exercise['name']}")
    slot = _for_good_slot(conn, session["card_id"], old_exercise_id, exercise) if for_good else None
    if conn.execute(
        "SELECT 1 FROM prescribed_set WHERE session_id = ? AND exercise_id = ?",
        (session_id, exercise_id),
    ).fetchone():
        raise SwapConflict(f"this session already has {exercise['name']}")

    with conn:
        conn.execute(
            "UPDATE prescribed_set SET exercise_id = ?, load = 0 WHERE id = ?",
            (exercise_id, prescribed_set_id),
        )
        if slot is not None:
            # Last, because it commits: its commit lands the write above with
            # it, and a refusal inside it rolls both back.
            edit_slot(
                conn,
                slot["id"],
                exercise_id=exercise_id,
                load=0,
                increment=None,
                seed_floor=session_id - 1,
            )
    if session["finished_at"] is not None:
        on_correction(conn, today, repaired_on=date.fromisoformat(session["occurred_on"]))
    return None if slot is None else int(slot["id"])
