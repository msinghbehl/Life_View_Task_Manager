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
from core.economy_fold import forgone, growth, lost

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


@router.get("/growth")
def growth_route(
    since: str = Query(...),
    until: str = Query(...),
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    """The windowed Growth total — `Σ xp_delta` within `[since, until]`.

    ⚠️ Added because `Growth`'s headline figure had **no endpoint to read
    it from**, and was being inferred from `area-share`'s reduced
    fraction instead: a Fitness share of `Fraction(1, 2)` means 50%, and
    that denominator has nothing to do with the XP total. The page
    reported `+3 XP` against a real total of 120.

    ⚠️ Carries `since` back in the response. Every XP figure in this
    system is windowed and states its baseline, and **no lifetime total
    is ever rendered** ([LVTM-0012](../docs/adr/0012-xp-is-windowed-growth-from-a-baseline.md));
    returning the number without its window is how one becomes the other.
    """
    try:
        since_date = date.fromisoformat(since)
        until_date = date.fromisoformat(until)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"invalid date: {exc}") from exc

    try:
        growth_xp = growth(conn, since_date, until_date, today)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {"since": since, "until": until, "growth_xp": growth_xp}
