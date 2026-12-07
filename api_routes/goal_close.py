"""Close a dated Goal (ticket 161; LVTM-0009: the web settles, LVTM-0011:
reaching a target is a prompt, never a state change).

```
POST /goals/{goal_id}/achieved   -> core.goals.mark_achieved
POST /goals/{goal_id}/missed     -> core.goals.mark_missed
```

No body: the date is today (Pacific). Irreversible, with no undo. A second
close, or an Open-ended Goal, is a 409 carrying the core function's own
message, never `{"ok": true}` for a write that changed nothing.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Callable
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from api_routes.deps import get_conn, get_today
from core.goals import get_goal, mark_achieved, mark_missed

# No prefix: mounted under `/goals` by `api_routes/goals_overdue.py`.
router = APIRouter(tags=["goals"])


class NoBody(BaseModel):
    """An empty body is fine; any field is a 422."""

    model_config = ConfigDict(extra="forbid")


def _close(
    close: Callable[[sqlite3.Connection, int, date], None],
    status: str,
    goal_id: int,
    conn: sqlite3.Connection,
    today: date,
) -> dict[str, object]:
    row = get_goal(conn, goal_id)
    if row is None or row["deleted_at"] is not None:
        raise HTTPException(status_code=404, detail=f"Goal id={goal_id} does not exist")
    try:
        close(conn, goal_id, today)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"ok": True, "status": status}


@router.post("/{goal_id}/achieved")
def achieved_route(
    goal_id: int, body: NoBody | None = None,
    conn: sqlite3.Connection = Depends(get_conn), today: date = Depends(get_today),
) -> dict[str, object]:
    return _close(mark_achieved, "achieved", goal_id, conn, today)


@router.post("/{goal_id}/missed")
def missed_route(
    goal_id: int, body: NoBody | None = None,
    conn: sqlite3.Connection = Depends(get_conn), today: date = Depends(get_today),
) -> dict[str, object]:
    return _close(mark_missed, "missed", goal_id, conn, today)
