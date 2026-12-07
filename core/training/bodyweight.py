"""Bodyweight is a load, not an unknown (ticket 144).

Load 0 on a `prescribed_set` is two different statements: before anything is
logged it is "unknown" (ticket 112's ramp-in), after sets were logged at 0 it
is "I did this at bodyweight". A `prescribed_set` is **bodyweight** iff its
load is 0 and either

- the exercise's equipment is `body only`, or
- the lifter's latest logged sets for the exercise were all at load 0.

"Latest" is the open Session's own live sets when it has any, else the most
recent finished Session of the Program that logged any. A first-ever 0 on a
`machine` has no history, so it stays unknown. Nothing is stored: this is a
fold over `logged_set`, recomputed on every read (LVTM-0006).
"""
from __future__ import annotations

import sqlite3

from core.training.exercises import get_exercise_or_raise

# What a bodyweight exercise resolves as for increments, whatever its class:
# the reps path `progression_rule.REPS_ONLY_EQUIPMENT` already has.
BODYWEIGHT_EQUIPMENT = "body only"


def _live_loads(conn: sqlite3.Connection, session_id: int, exercise_id: int) -> list[int]:
    return [
        row["load"]
        for row in conn.execute(
            "SELECT l.load FROM logged_set l "
            "JOIN prescribed_set ps ON ps.id = l.prescribed_set_id "
            "WHERE l.session_id = ? AND ps.exercise_id = ? AND l.voided_at IS NULL",
            (session_id, exercise_id),
        ).fetchall()
    ]


def _latest_loads(
    conn: sqlite3.Connection, program_id: int, exercise_id: int, session_id: int | None
) -> list[int]:
    """The live set loads of the latest evidence, `[]` when there is none."""
    if session_id is not None:
        own = _live_loads(conn, session_id, exercise_id)
        if own:
            return own
    for row in conn.execute(
        "SELECT s.id FROM session s WHERE s.program_id = ? AND s.id != ? "
        "AND s.finished_at IS NOT NULL AND s.deleted_at IS NULL "
        "ORDER BY s.finished_at DESC, s.id DESC",
        (program_id, session_id if session_id is not None else 0),
    ).fetchall():
        loads = _live_loads(conn, row["id"], exercise_id)
        if loads:
            return loads
    return []


def is_bodyweight(
    conn: sqlite3.Connection,
    *,
    program_id: int,
    exercise_id: int,
    load: int,
    session_id: int | None = None,
) -> bool:
    """Whether a `load` of this exercise, in this Program, means bodyweight.
    `session_id` is the Session being read, whose own sets count first."""
    if load != 0:
        return False
    if get_exercise_or_raise(conn, exercise_id)["equipment"] == BODYWEIGHT_EQUIPMENT:
        return True
    loads = _latest_loads(conn, program_id, exercise_id, session_id)
    return bool(loads) and all(ld == 0 for ld in loads)


def slot_is_bodyweight(conn: sqlite3.Connection, slot: sqlite3.Row) -> bool:
    """`is_bodyweight` for a Slot's own seed, with no Session being read."""
    program_id = conn.execute(
        "SELECT program_id FROM card WHERE id = ?", (slot["card_id"],)
    ).fetchone()["program_id"]
    return is_bodyweight(
        conn, program_id=program_id, exercise_id=slot["exercise_id"], load=slot["load"]
    )
