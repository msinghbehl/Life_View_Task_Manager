"""Motivation's first, library-free source: **derived history**
(07 D4) -- "47 days running -- your best ever." A fold over
`core.habit_log`/`core.allowance_log`'s own streak folds, free and
impossible to exhaust, so it is always tried before the curated
quote/clip pools.

⚠️ No wall-clock calls anywhere in this module -- `today` is explicit.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.allowance_log import best_streak as allowance_best_streak
from core.allowance_log import current_streak as allowance_current_streak
from core.habit_log import best_streak as habit_best_streak
from core.habit_log import current_streak as habit_current_streak


def best_ever_line(conn: sqlite3.Connection, today: date) -> str | None:
    """The single strongest "at an all-time high, right now" line
    available -- a live streak whose `current_streak` equals its
    `best_streak` (LVTM-0040: the Best is a fold), longest first, then
    lowest id for stability. `None` if nothing currently qualifies."""
    candidates: list[tuple[int, str]] = []

    for row in conn.execute("SELECT id, name FROM habit_live ORDER BY id").fetchall():
        habit_id = int(row["id"])
        current = habit_current_streak(conn, habit_id, today)
        if current > 0 and current == habit_best_streak(conn, habit_id, today):
            candidates.append((current, f"🔥 {row['name']}: {current} days running -- your best ever."))

    for row in conn.execute("SELECT id, name FROM allowance_live ORDER BY id").fetchall():
        allowance_id = int(row["id"])
        current = allowance_current_streak(conn, allowance_id, today)
        if current > 0 and current == allowance_best_streak(conn, allowance_id, today):
            candidates.append((current, f"🔥 {row['name']}: {current} periods running -- your best ever."))

    if not candidates:
        return None
    candidates.sort(key=lambda pair: -pair[0])
    return candidates[0][1]
