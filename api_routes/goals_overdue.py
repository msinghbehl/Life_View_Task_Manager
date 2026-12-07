"""`GET /goals/overdue` -- the Alert Zone's overdue-Goals list
(`web/src/lib/goalsApi.ts::overdueGoalsApi`), closing the gap that
module's own docstring names: `GoalStatus` has no `overdue` value and
none of the nine phase-6 widgets return slip-count/days-overdue.

Thin serializer only -- the actual fold lives in the new
`core.goal_overdue` module (nothing here is stored, LVTM-0006).
"""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends

from api_routes.deps import get_conn, get_today
from api_routes.goal_checkpoints import router as goal_checkpoints_router
from api_routes.goal_close import router as goal_close_router
from api_routes.goal_extend import router as goal_extend_router
from api_routes.goal_links import router as goal_links_router
from core.goal_overdue import list_overdue_goals

router = APIRouter(prefix="/goals", tags=["goals"])
# ⚠️ Mounted here, not in api.py: that file is pinned at its 2026-11-01 size
# and `/goals` is already this router's prefix.
router.include_router(goal_links_router)
router.include_router(goal_checkpoints_router)
router.include_router(goal_close_router)
router.include_router(goal_extend_router)


@router.get("/overdue")
def list_overdue_goals_route(
    conn: sqlite3.Connection = Depends(get_conn), today: date = Depends(get_today)
) -> list[dict[str, object]]:
    return [
        {
            "goal_id": g.goal_id,
            "name": g.name,
            "area_id": g.area_id,
            "days_overdue": g.days_overdue,
            "slips_exhausted": g.slips_exhausted,
        }
        for g in list_overdue_goals(conn, today)
    ]
