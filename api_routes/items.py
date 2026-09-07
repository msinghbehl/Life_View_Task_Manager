"""Completing a Task — the one Item state change the web UI may make.

⚠️ `api_routes/edit.py` refuses `PATCH item.status` outright, and says
why: *"status is special — complete a task with `core.items.complete_task`
or delete it with `core.items.delete_item`. This is an event record, not
a setting."* That refusal was correct and has always been correct. What
was missing is the route it points at, so `Today` could list a Task due
today and offer no way to finish it — the user tapped a row expecting it
to close and nothing happened.

A completion is an **event**, which is why it is a POST to its own path
rather than a field on an edit: `completed_on` is stamped, the heatmap
Mark and the XP fold both read it, and a dateless Task earns neither
(LVTM-0013/LVTM-0022). None of that is expressible as "set a column".
"""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, HTTPException

from api_routes.deps import get_conn, get_today
from core.items import complete_task, get_item

router = APIRouter(prefix="/items", tags=["items"])


@router.post("/{item_id}/complete")
def complete_item_route(
    item_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    """Move a Task `Open -> Done`, stamping today as `completed_on`.

    ⚠️ Refuses an Idea or a Note. `core.items.complete_task` enforces
    that itself — Ideas and Notes never reach `Done`, they are promoted
    or deleted — and this route lets that refusal through as a 400 rather
    than second-guessing it. Deliberately not caught and softened: a Note
    silently "completing" would put a status on a row nothing reads it
    from.
    """
    if get_item(conn, item_id) is None:
        raise HTTPException(status_code=404, detail=f"item {item_id} does not exist")
    try:
        complete_task(conn, item_id, completed_on=today)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}
