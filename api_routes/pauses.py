"""Freezing ONE commitment for a day — `POST`/`DELETE
/habits/{id}/pause` and the Allowance twin (ticket 98).

⚠️ **Today or later only, exactly like `core.day_freeze`.** Ticket 84
settled this and its reasoning transfers verbatim: *"'Freeze last
Tuesday' and 'freeze today' are the same sentence and two different
acts; shipping one button for both is exactly the conflation it
forbids."* A freeze of a still-winnable day is a **prediction**; one
taken after the day closed is a **Correction** (LVTM-0025) and belongs
on its own surface, not behind the same tap.

That clock rule -- not the `reason` field -- is what stops this becoming
a save-from-slip-up button. The reason is recorded for pattern, never
folded; the freeze COUNT (`core.pause_visibility`) is what makes the
habit of pressing it visible.

⚠️ Un-freezing is refused for a past day too, and the symmetry is
load-bearing: without it a day could be frozen today and un-frozen next
week, re-introducing the retroactive verdict change through the back
door. 83 made the same call for the whole-day freeze.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api_routes.countdown import router as countdown_router
from api_routes.deps import get_conn, get_today
from core.allowance_log import add_pause as add_allowance_pause
from core.allowance_log import void_pause as void_allowance_pause
from core.habit_log import add_pause as add_habit_pause
from core.habit_log import void_pause as void_habit_pause
from core.pause_visibility import (
    pause_days_in_month,
    pause_days_in_window,
    pause_month_history,
)
from core.sources import Source

router = APIRouter(tags=["pauses"])
# ⚠️ Mounted here, not in api.py: that file is pinned at its 2026-11-01 size,
# and `/countdown` is top-level (147c D5), so it needs a router with no prefix.
router.include_router(countdown_router)


class PauseRequest(BaseModel):
    """`until` defaults to `day` — a one-day freeze, the overwhelmingly
    common case and the one the UI button sends."""

    day: str
    until: str | None = None
    reason: str | None = None


def _parse_day(raw: str) -> date:
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"{raw!r} is not a valid ISO date") from exc


def _refuse_the_past(day: date, today: date, verb: str) -> None:
    if day < today:
        raise HTTPException(
            status_code=400,
            detail=(
                f"cannot {verb} {day.isoformat()} — it has already closed. Freezing a "
                "day that is no longer winnable rewrites a settled verdict, which is a "
                "Correction, not a freeze."
            ),
        )


def _pause(
    conn: sqlite3.Connection, today: date, body: PauseRequest, kind: str, entity_id: int
) -> dict[str, object]:
    day = _parse_day(body.day)
    until = _parse_day(body.until) if body.until else day
    _refuse_the_past(day, today, "freeze")
    writer = add_habit_pause if kind == "habit" else add_allowance_pause
    try:
        pause_id = writer(conn, entity_id, day, until, today, body.reason, source=Source.WEB)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": pause_id, "day": body.day, "until": until.isoformat(), "frozen": True}


def _unpause(
    conn: sqlite3.Connection, today: date, pause_id: int, kind: str, entity_id: int
) -> None:
    table = "habit_pause" if kind == "habit" else "allowance_pause"
    column = "habit_id" if kind == "habit" else "allowance_id"
    row = conn.execute(
        f"SELECT paused_from FROM {table} WHERE id = ? AND {column} = ?", (pause_id, entity_id)
    ).fetchone()
    if row is None:
        raise HTTPException(
            status_code=404, detail=f"pause {pause_id} does not exist for {kind} {entity_id}"
        )
    _refuse_the_past(date.fromisoformat(row["paused_from"]), today, "unfreeze")
    voider = void_habit_pause if kind == "habit" else void_allowance_pause
    try:
        voider(conn, entity_id, pause_id, today)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/habits/{habit_id}/pause", status_code=201)
def freeze_habit(
    habit_id: int,
    body: PauseRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    return _pause(conn, today, body, "habit", habit_id)


@router.delete("/habits/{habit_id}/pause/{pause_id}", status_code=204)
def unfreeze_habit(
    habit_id: int,
    pause_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> None:
    _unpause(conn, today, pause_id, "habit", habit_id)


@router.post("/allowances/{allowance_id}/pause", status_code=201)
def freeze_allowance(
    allowance_id: int,
    body: PauseRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    return _pause(conn, today, body, "allowance", allowance_id)


@router.delete("/allowances/{allowance_id}/pause/{pause_id}", status_code=204)
def unfreeze_allowance(
    allowance_id: int,
    pause_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> None:
    _unpause(conn, today, pause_id, "allowance", allowance_id)


@router.get("/{entity_kind}/{entity_id}/pause-history")
def pause_history(
    entity_kind: str,
    entity_id: int,
    days: int = 30,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    """The freeze count the UI renders beside the streak. ⚠️ The whole
    point of the feature: a streak protected by freezes must show them."""
    if entity_kind not in ("habit", "allowance"):
        raise HTTPException(status_code=404, detail=f"unknown entity kind {entity_kind!r}")
    if days < 1:
        raise HTTPException(status_code=400, detail="days must be at least 1")
    from datetime import timedelta

    window = pause_days_in_window(
        conn, entity_kind, entity_id, today - timedelta(days=days - 1), today
    )
    # ⚠️ Ticket 117. The trend is the point. A monthly count that resets
    # with no previous bucket in view hands you a clean slate on the 1st,
    # which is the save-from-slip-up softening ticket 98 refused — the
    # history is what pays for the reset.
    history = pause_month_history(conn, entity_kind, entity_id, today, months=6)
    return {
        "frozen_days": window.days,
        "window_days": window.window_days,
        "reasons": list(window.reasons),
        "this_month": pause_days_in_month(
            conn, entity_kind, entity_id, today.year, today.month
        ).days,
        "months": [
            {"month": m.month, "days": m.days, "reasons": list(m.reasons)} for m in history
        ],
    }
