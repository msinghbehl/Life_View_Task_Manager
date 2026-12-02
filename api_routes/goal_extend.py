"""Extend a dated Goal (ticket 163 D4; LVTM-0009: the web configures).

```
POST /goals/{goal_id}/extend   {target_date, reason}  -> core.goal_extensions.extend_goal
```

409 when the Goal is closed, open-ended or out of extensions (the core
function's own message); 422 for a date that is not a date, in the past or
not after the current one, and for an empty reason. Both fields are typed
`Any` so a wrong-typed value reaches the refusal rather than the
framework's (ticket 32).
"""
from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from api_routes.deps import get_conn, get_today
from core.goal_extensions import MAX_EXTENSIONS, extend_goal, slip_count
from core.goals import get_goal

# No prefix: mounted under `/goals` by `api_routes/goals_overdue.py`.
router = APIRouter(tags=["goals"])

# `core` refusals that are about the Goal's state, not the request's values.
_STATE_REFUSALS = ("already settled", "already been extended", "only a Dated Goal")


class ExtendBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_date: Any = None
    reason: Any = None


@router.post("/{goal_id}/extend")
def extend_route(
    goal_id: int, body: ExtendBody,
    conn: sqlite3.Connection = Depends(get_conn), today: date = Depends(get_today),
) -> dict[str, object]:
    goal = get_goal(conn, goal_id)
    if goal is None or goal["deleted_at"] is not None:
        raise HTTPException(status_code=404, detail=f"Goal id={goal_id} does not exist")
    if not isinstance(body.target_date, str):
        raise HTTPException(status_code=422, detail="target_date must be an ISO date (YYYY-MM-DD)")
    if not isinstance(body.reason, str):
        raise HTTPException(status_code=422, detail="Extend requires a written reason")
    try:
        new_date = date.fromisoformat(body.target_date)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="target_date must be an ISO date (YYYY-MM-DD)") from exc
    try:
        extend_goal(conn, goal_id, new_date, body.reason, today)
    except ValueError as exc:
        status = 409 if any(m in str(exc) for m in _STATE_REFUSALS) else 422
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    return {"ok": True, "target_date": new_date.isoformat(), "slip_count": slip_count(conn, goal_id), "max": MAX_EXTENSIONS}
