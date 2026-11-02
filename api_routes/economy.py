"""`GET /economy/lost-forgone` -- Growth's Lost/Forgone side-by-side row
(`web/src/lib/economyApi.ts::economyApi`), closing a gap ticket 28
left open: none of the nine phase-6 widgets separate LVTM-0014's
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
from core.economy_explain import explain_forgone
from core.economy_fold import forgone, growth, lost
from core.economy_monthly import monthly_by_area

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


@router.get("/forgone-detail")
def forgone_detail_route(
    since: str = Query(...),
    until: str = Query(...),
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    """What produced the Forgone figure — one explained row per
    (entity, day), largest first (ticket 76).

    ⚠️ `Growth` rendered Forgone as a bare integer, so the number named
    no entity, no day and no reason: *"I woke up and saw 10 in forgone
    XP, but I have no clue what caused this."* A figure you cannot
    attribute is one you cannot act on, and Forgone is the one figure
    whose whole purpose is to be acted on.

    ⚠️ Returns `forgone_xp` alongside the rows, from the same
    `core.economy_fold` walk, so a client can assert the rows add up
    rather than trusting that they do.
    """
    try:
        since_date = date.fromisoformat(since)
        until_date = date.fromisoformat(until)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"invalid date: {exc}") from exc

    try:
        rows = explain_forgone(conn, since_date, until_date, today)
        total = forgone(conn, since_date, until_date, today)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "since": since,
        "until": until,
        "forgone_xp": total,
        "items": [
            {
                "entity_kind": r.entity_kind,
                "entity_id": r.entity_id,
                "name": r.name,
                "area_id": r.area_id,
                "on": r.on.isoformat(),
                "xp": r.xp,
                "units": r.units,
                "period_start": r.period_start.isoformat() if r.period_start else None,
                "period_end": r.period_end.isoformat() if r.period_end else None,
                "headline": r.headline,
                "note": r.note,
            }
            for r in rows
        ],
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


@router.get("/monthly")
def monthly_route(
    since: str = Query(...),
    until: str = Query(...),
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    """Growth/Lost/Forgone per month, each broken down by Area (ticket
    124) -- `Growth`'s "Month by month" section.

    ⚠️ Deliberately has **no total across months**: a sum of every month
    since launch is a lifetime total by another name (LVTM-0012). Each
    month carries its own `since`/`until` instead, and its Area cells sum
    exactly to its own figures (`core.economy_monthly.apportion`).
    """
    try:
        since_date = date.fromisoformat(since)
        until_date = date.fromisoformat(until)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"invalid date: {exc}") from exc

    try:
        months = monthly_by_area(conn, since_date, until_date, today)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "since": since,
        "until": until,
        "months": [
            {
                "month": m.month,
                "since": m.since.isoformat(),
                "until": m.until.isoformat(),
                "partial": m.partial,
                "growth_xp": m.growth_xp,
                "lost_xp": m.lost_xp,
                "forgone_xp": m.forgone_xp,
                "areas": [
                    {
                        "area_id": a.area_id,
                        "label": a.label,
                        "growth_xp": a.growth_xp,
                        "lost_xp": a.lost_xp,
                        "forgone_xp": a.forgone_xp,
                    }
                    for a in m.areas
                ],
            }
            for m in months
        ],
    }
