"""`GET /economy/lost-forgone` -- Growth's Lost/Forgone side-by-side row
(`web/src/lib/gapApi.ts::economyApi`), closing the gap that module's own
docstring names: none of the nine phase-6 widgets separate LVTM-0014's
realized **Lost** figure from LVTM-0013's counterfactual **Forgone**
figure.

Thin serializer over `core.economy_fold.lost`/`forgone`, which are
already exactly this shape. ⚠️ These two numbers must never be summed
into one total here or anywhere else (CONTEXT.md "Forgone": "the two
side by side and never double-counted").
"""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from api_routes.deps import get_conn, get_today
from core.economy_fold import forgone, lost

router = APIRouter(prefix="/economy", tags=["economy"])


@router.get("/lost-forgone")
def lost_forgone_route(
    since: str = Query(...),
    until: str = Query(...),
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    try:
        since_date = date.fromisoformat(since)
        until_date = date.fromisoformat(until)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"invalid date: {exc}") from exc

    try:
        lost_xp = lost(conn, since_date, until_date, today)
        forgone_xp = forgone(conn, since_date, until_date, today)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "since": since,
        "until": until,
        "lost_xp": lost_xp,
        "forgone_xp": forgone_xp,
    }
