"""`POST /entries` -- closes another of ticket 28's
`NOT_YET_ON_SERVER` gaps: `entryApi.log` (`web/src/lib/entriesApi.ts`), the write path behind
`LogEntrySheet`.

⚠️ **Never write an Entry against zero Allowances** (CONTEXT.md
"Allowance", `core.entries.create_entry`'s own docstring) -- there is no
`Unsorted`-style fallback, because `Remaining` is a fold over Entries and
an unplaced one would make the gauge silently wrong rather than loudly
absent. This route rejects an empty `allowance_ids` itself, before ever
reaching `core`, so the 400 names the real reason instead of surfacing
whatever `core.entries.create_entry`'s own guard message happens to say.

`amount` arrives as a human-typed decimal string (LVTM-0007: never a
float) and is scaled through the *Allowance's own* `Unit` -- this route
never accepts a `unit` field from the caller, both because
`LogEntryPayload` (`entriesApi.ts`) doesn't send one and because trusting a
client-supplied unit instead of the Allowance's actual stored one would
let a mismatched unit slip past `core.entries.create_entry`'s own
cross-Allowance unit check for the *first* Allowance named (every
Allowance after the first is still checked against it there).
"""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from api_routes.deps import get_conn, get_today
from core.allowances import get_live_allowance_or_raise
from core.entries import create_entry, list_entries_on, nutrition_logged_on, void_entry
from core.sources import Source
from core.units import Unit

router = APIRouter(prefix="/entries", tags=["entries"])


class LogEntryRequest(BaseModel):
    allowance_ids: list[int]
    amount: str
    occurred_on: str
    note: str | None = None


@router.post("", status_code=201)
def create_entry_route(
    body: LogEntryRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    if not body.allowance_ids:
        raise HTTPException(
            status_code=400,
            detail="an Entry must name at least one Allowance -- there is "
            "no Unsorted-style fallback (CONTEXT.md 'Allowance')",
        )

    try:
        occurred_on = date.fromisoformat(body.occurred_on)
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail=f"{body.occurred_on!r} is not a valid ISO date"
        ) from exc
    if occurred_on > today:
        raise HTTPException(status_code=400, detail="cannot log an Entry for a future date")

    # The Entry's unit is the *first named Allowance's* own stored unit,
    # never a caller-supplied one -- `LogEntryPayload` sends no `unit`
    # field at all, and `create_entry` below still independently checks
    # every other named Allowance against it.
    try:
        first_allowance = get_live_allowance_or_raise(conn, body.allowance_ids[0])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        unit = Unit(first_allowance["unit"])
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail=f"unknown unit {first_allowance['unit']!r}"
        ) from exc

    try:
        amount = unit.parse(body.amount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        entry_id = create_entry(
            conn, amount, unit, occurred_on, body.allowance_ids, today,
            note=body.note, source=Source.WEB,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {"id": entry_id}


@router.get("")
def list_entries_route(
    on: str = Query(...),
    conn: sqlite3.Connection = Depends(get_conn),
) -> list[dict[str, object]]:
    """Every live Entry logged on one day.

    ⚠️ Added because there was no way to see what had actually been
    recorded. A calorie gauge reading 1,122 tells you the total and
    nothing about which rows produced it, so a mis-resolved food (a
    chicken breast logged at 110 cal instead of 190) is invisible until
    the total looks wrong -- and by then there is no way to find the row
    that caused it.
    """
    try:
        day = date.fromisoformat(on)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"invalid date: {exc}") from exc
    return list_entries_on(conn, day)


@router.get("/nutrition")
def nutrition_route(
    on: str = Query(...),
    conn: sqlite3.Connection = Depends(get_conn),
) -> list[dict[str, object]]:
    """What was eaten on one day, one row per food with totals."""
    try:
        day = date.fromisoformat(on)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"invalid date: {exc}") from exc
    return nutrition_logged_on(conn, day)


@router.delete("/{entry_id}")
def void_entry_route(
    entry_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    """Void one Entry -- the undo for a mis-logged amount (ticket 90).

    ⚠️ **Void, not delete.** `Remaining`, the Breach verdict, the heatmap
    Mark and the XP are all folds over the Entry log, so voiding one
    re-folds every figure it ever touched, immediately and without a
    repair step (LVTM-0026). The row itself stays (LVTM-0002).

    ⚠️ **Ticket 113 — this voids the whole food log, not one row.** A
    single capture writes two or three Entries (calories, protein, and
    any linked COUNT) and nothing used to tie them together, so removing
    a logged coffee removed a THIRD of it: the Caffeine cap came back to 3
    while 100 calories of it stayed on the day. The response says how
    many rows actually went, so the UI can report it rather than quietly
    moving three gauges on one tap.

    ⚠️ This is the counterpart the gauge row never had: `+` could add but
    nothing could take back, so a mis-tap or a wrong quantity could only
    be fixed from a terminal. An affordance that can only ever increase a
    number is not an affordance for logging, it is one for regret.
    """
    try:
        voided = void_entry(conn, entry_id, today)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"voided": voided, "count": len(voided)}
