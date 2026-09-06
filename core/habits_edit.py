"""Habit editing (ticket 32 Phase A)."""
from __future__ import annotations

import sqlite3
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass


def edit_habit(
    conn: sqlite3.Connection, habit_id: int, *, name: str | None = None, area_id: int | None = None
) -> None:
    """Edit Habit name/area_id (D4: validation in core)."""
    from core.areas import validate_area_id
    from core.habits import get_live_habit_or_raise

    get_live_habit_or_raise(conn, habit_id)
    if name is not None:
        if not (name := name.strip()):
            raise ValueError("Habit name must not be empty")
    if area_id is not None:
        validate_area_id(conn, area_id)
    if name is not None:
        conn.execute("UPDATE habit SET name = ? WHERE id = ?", (name, habit_id))
    if area_id is not None:
        conn.execute("UPDATE habit SET area_id = ? WHERE id = ?", (area_id, habit_id))
    if name is not None or area_id is not None:
        conn.commit()
