"""Calibration -- the first two weeks of an exercise settle a weight, never
jump (ticket 139; LVTM-0033 amended).

A Program's first Session of an exercise freezes `load = 0` ("pick your
weight", ticket 112). Adding a jump to that 0 opened the next Session at 40 lb
on a lift the user did at 140. So an exercise has a calibration window, a fold
over the Sessions (nothing is stored):

```
calibration_start(program, exercise) = earliest occurred_on of a finished, live
    Session of the Program with a live logged_set on that exercise
a Session is a calibration session iff occurred_on < start + CALIBRATION_DAYS
```

`calibrated_verdict` is what such a Session says: the weight to open at next,
never an increment. It is a separate rule from `progression_rule.
progress_from_log`, which stays the post-window double progression.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.training.progression_rule import format_load

CALIBRATION_DAYS = 14


def calibration_start(conn: sqlite3.Connection, program_id: int, exercise_id: int) -> date | None:
    """The date the exercise's window opened in this Program, or `None` when
    no finished Session has logged it yet. Keyed on the exercise across the
    Program's Cards: the window is about the movement, not the Card."""
    row = conn.execute(
        "SELECT MIN(s.occurred_on) AS start FROM session s "
        "JOIN prescribed_set ps ON ps.session_id = s.id "
        "WHERE s.program_id = ? AND ps.exercise_id = ? "
        "AND s.finished_at IS NOT NULL AND s.deleted_at IS NULL "
        "AND EXISTS (SELECT 1 FROM logged_set l WHERE l.prescribed_set_id = ps.id "
        "AND l.voided_at IS NULL)",
        (program_id, exercise_id),
    ).fetchone()
    return date.fromisoformat(row["start"]) if row["start"] is not None else None


def calibration_window(
    conn: sqlite3.Connection, session: sqlite3.Row, exercise_id: int
) -> date | None:
    """The date this exercise's window ends if `session` sits inside it, else
    `None`. A Session that is not finished starts no window, so with none
    finished yet the window is taken to open on the Session's own date."""
    start = calibration_start(conn, session["program_id"], exercise_id)
    occurred_on = date.fromisoformat(session["occurred_on"])
    if start is None:
        start = occurred_on
    end = start + timedelta(days=CALIBRATION_DAYS)
    return end if occurred_on < end else None


def calibrated_verdict(
    *, rep_lo: int, rep_hi: int, load: int, logged_sets: list[tuple[int, int]]
) -> dict:
    """Where a calibration Session says to open next, from its live
    `(reps, load)` sets and the prescribed set's own rep range:

    - some sets in range  -> the heaviest load among them
    - else some above     -> the heaviest load lifted (under-loaded)
    - else all below      -> the lightest load lifted (over-loaded)
    - no sets             -> the prescribed load, unchanged
    """
    if not logged_sets:
        reason, next_load = "no_data", load
    else:
        in_range = [ld for reps, ld in logged_sets if rep_lo <= reps <= rep_hi]
        if in_range:
            reason, next_load = "in_range", max(in_range)
        elif any(reps > rep_hi for reps, _ in logged_sets):
            reason, next_load = "above_range", max(ld for _, ld in logged_sets)
        else:
            reason, next_load = "below_range", min(ld for _, ld in logged_sets)
    return {
        "status": "calibrating",
        "reason": reason,
        "increments": 0,
        "next_load": next_load,
        "next_rep_lo": rep_lo,
        "next_rep_hi": rep_hi,
        "next_target_reps": rep_hi,
        "basis": {"reps": [reps for reps, _ in logged_sets], "rir": None},
        "summary": _summary(reason, next_load),
    }


def _summary(reason: str, next_load: int) -> str:
    if reason == "no_data":
        return "calibrating — nothing logged"
    return f"calibrating — next at {format_load(next_load)}"
