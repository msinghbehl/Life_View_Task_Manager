"""Item editing (ticket 32 Phase A)."""
from __future__ import annotations

import sqlite3
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass


def edit_item(
    conn: sqlite3.Connection, item_id: int, *, body: str | None = None, area_id: int | None = None
) -> None:
    """Edit Item body/area_id (D4: validation in core)."""
    from core.areas import validate_area_id
    from core.items import get_item_or_raise

    get_item_or_raise(conn, item_id)
    if body is not None:
        if not (body := body.strip()):
            raise ValueError("Item body must not be empty")
    if area_id is not None:
        validate_area_id(conn, area_id)
    if body is not None:
        conn.execute("UPDATE item SET body = ? WHERE id = ?", (body, item_id))
    if area_id is not None:
        conn.execute("UPDATE item SET area_id = ? WHERE id = ?", (area_id, item_id))
    if body is not None or area_id is not None:
        conn.commit()
