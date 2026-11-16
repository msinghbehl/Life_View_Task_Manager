"""`GET /countdown?today=` -- the Countdown's state and level, or `null`
(ticket 147c D5; LVTM-0037). Thin serializer over `core.countdown`.

`habit_ids`/`allowance_ids` are what Today's block absorbs: the browser is
handed the link set, never recomputes it (147c D7).
"""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends

from api_routes.deps import get_conn, get_today
from core.countdown import countdown_level, countdown_state

router = APIRouter(tags=["countdown"])


@router.get("/countdown")
def countdown_route(
    today: date | None = None, conn: sqlite3.Connection = Depends(get_conn),
    wall_today: date = Depends(get_today),
) -> dict[str, object] | None:
    state = countdown_state(conn, today or wall_today)
    return None if state is None else {**state, "level": countdown_level(state)}
