"""The two reads of a prescribed_set's live logged sets that the progression
fold judges (split out of `core/training/progression.py` to keep it under this
project's ~300-line convention; ticket 144 pushed it over)."""
from __future__ import annotations

import sqlite3

# `session_rir` (0030) was not rebuilt by ticket 151, so its 1 still means
# "1-2 left", which is 2 in `logged_set`'s codes. Read it through this map only.
_LEGACY_RIR = {0: 0, 1: 2, 3: 3}


def logged_reps_and_rir(
    conn: sqlite3.Connection, prescribed_set_id: int
) -> tuple[list[int], int | None]:
    """Live (non-voided) logged reps, in `set_no` order, and this
    prescribed_set's effort: the hardest (minimum) per-set `rir` among its
    live sets, else the legacy per-exercise `session_rir` row, else `None`
    (ticket 140). The hardest set decides, the conservative read."""
    rows = conn.execute(
        "SELECT reps, rir FROM logged_set WHERE prescribed_set_id = ? AND voided_at IS NULL "
        "ORDER BY set_no",
        (prescribed_set_id,),
    ).fetchall()
    efforts = [row["rir"] for row in rows if row["rir"] is not None]
    if efforts:
        return [row["reps"] for row in rows], min(efforts)
    legacy = conn.execute(
        "SELECT rir FROM session_rir WHERE prescribed_set_id = ?", (prescribed_set_id,)
    ).fetchone()
    return [row["reps"] for row in rows], (_LEGACY_RIR[legacy["rir"]] if legacy is not None else None)


def live_loaded_sets(conn: sqlite3.Connection, prescribed_set_id: int) -> list[tuple[int, int]]:
    return [
        (row["reps"], row["load"])
        for row in conn.execute(
            "SELECT reps, load FROM logged_set WHERE prescribed_set_id = ? AND voided_at IS NULL "
            "ORDER BY set_no",
            (prescribed_set_id,),
        ).fetchall()
    ]
