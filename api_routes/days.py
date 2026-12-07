"""Freezing a day — `GET`/`POST`/`DELETE /days/{day}/freeze` (ticket 83).

A frozen day treats every Habit and Allowance as paused: nothing is due,
nothing is forgone, no streak breaks — and anything logged anyway still
earns, which `core.day_freeze` explains and which needed no economic
change at all.

⚠️ Tasks are deliberately not covered (see `core/day_freeze.py`), and a
**past** day is refused rather than silently accepted: freezing a closed
day would rewrite a settled verdict, which is a Correction (LVTM-0025)
and a separate act.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api_routes.deps import get_conn, get_today
from core.day_freeze import freeze_day, freeze_reason, is_frozen, unfreeze_day
from core.sources import Source

router = APIRouter(prefix="/days", tags=["days"])


class FreezeRequest(BaseModel):
    reason: str | None = None


def _parse_day(day: str) -> date:
    try:
        return date.fromisoformat(day)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"{day!r} is not a valid ISO date") from exc


@router.get("/{day}/freeze")
def get_freeze_route(
    day: str,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    """⚠️ Carries `can_change` so the client never has to re-derive the
    past-day rule. A UI that decided for itself when to show the control
    would be a second copy of a rule `core` already owns, and the two
    would drift — the shape of bug this project keeps finding."""
    parsed = _parse_day(day)
    return {
        "day": day,
        "frozen": is_frozen(conn, parsed),
        "reason": freeze_reason(conn, parsed),
        "can_change": parsed >= today,
    }


@router.post("/{day}/freeze", status_code=201)
def freeze_route(
    day: str,
    body: FreezeRequest | None = None,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    parsed = _parse_day(day)
    try:
        freeze_id = freeze_day(
            conn, parsed, today, body.reason if body else None, source=Source.WEB
        )
    except ValueError as exc:
        # ⚠️ 400, not 409. Both refusals here ("already closed", "already
        # frozen") are the caller asking for something the domain forbids,
        # and `core`'s own message says which -- surfaced verbatim rather
        # than flattened into a generic status the user cannot act on.
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": freeze_id, "day": day, "frozen": True}


@router.delete("/{day}/freeze", status_code=204)
def unfreeze_route(
    day: str,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> None:
    parsed = _parse_day(day)
    try:
        unfreeze_day(conn, parsed, today)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
