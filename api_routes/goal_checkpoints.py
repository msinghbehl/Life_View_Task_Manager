"""Plan a Goal into monthly Checkpoints, read them, and edit a weight target
(ticket 147b D3/D4/D6; LVTM-0009: the web configures).

```
POST  /goals/{goal_id}/plan                          convert + first Reading + Checkpoints
GET   /goals/{goal_id}/checkpoints?today=            both kinds, due_on order, current marked
PATCH /goals/{goal_id}/checkpoints/{checkpoint_id}   target_value only, weight only, before due_on
```

⚠️ Every body field is typed `Any` and the body is `extra="forbid"`: a
narrow annotation makes the framework reject a wrong-typed value before the
refusal here can explain itself (ticket 32).
"""
from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from api_routes.deps import get_conn, get_today
from core.goal_checkpoint_folds import checkpoint_folds
from core.goal_checkpoints import edit_checkpoint_target
from core.goal_plan import plan_goal
from core.goals import get_goal

# No prefix: mounted under `/goals` by `api_routes/goals_overdue.py`.
router = APIRouter(tags=["goals"])


class PlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_date: Any
    start_value: Any
    target_value: Any
    weight_targets: Any


class CheckpointEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_value: Any


def _int(label: str, raw: object) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise HTTPException(status_code=400, detail=f"{label} must be an integer, got {raw!r}")
    return raw


def _date(raw: object) -> date:
    if isinstance(raw, str):
        try:
            return date.fromisoformat(raw)
        except ValueError:
            pass
    raise HTTPException(status_code=400, detail=f"target_date must be YYYY-MM-DD, got {raw!r}")


def _goal_or_404(conn: sqlite3.Connection, goal_id: int) -> None:
    if get_goal(conn, goal_id) is None:
        raise HTTPException(status_code=404, detail=f"Goal id={goal_id} does not exist")


@router.post("/{goal_id}/plan", status_code=201)
def plan_route(
    goal_id: int, body: PlanRequest, conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    _goal_or_404(conn, goal_id)
    if not isinstance(body.weight_targets, list):
        raise HTTPException(status_code=400, detail="weight_targets must be a list of integers")
    try:
        plan_goal(
            conn, goal_id, today=today, target_date=_date(body.target_date),
            start_value=_int("start_value", body.start_value),
            target_value=_int("target_value", body.target_value),
            weight_targets=[_int("weight_targets[]", t) for t in body.weight_targets],
        )
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return checkpoint_folds(conn, goal_id, today)


@router.get("/{goal_id}/checkpoints")
def checkpoints_route(
    goal_id: int, today: date | None = None, conn: sqlite3.Connection = Depends(get_conn),
    wall_today: date = Depends(get_today),
) -> dict[str, object]:
    _goal_or_404(conn, goal_id)
    return checkpoint_folds(conn, goal_id, today or wall_today)


@router.patch("/{goal_id}/checkpoints/{checkpoint_id}")
def edit_checkpoint_route(
    goal_id: int, checkpoint_id: int, body: CheckpointEdit,
    conn: sqlite3.Connection = Depends(get_conn), today: date = Depends(get_today),
) -> dict[str, object]:
    try:
        edit_checkpoint_target(conn, goal_id, checkpoint_id, body.target_value, today)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return checkpoint_folds(conn, goal_id, today)
