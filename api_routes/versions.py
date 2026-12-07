"""The version-history trio (`GET`/`POST .../versions`,
`PATCH .../versions/{id}`) for Allowances and Habits -- closing more of
ticket 28's `NOT_YET_ON_SERVER` gaps (`web/src/lib/versionsApi.ts`) behind
`VersionManager`/`SupersedeSheet`/`CorrectSheet`. Task due-date versioning
routes live in `api_routes/task_versions.py` instead -- kept separate
purely to stay under this project's ~300-line convention. The Habit
Completion Backfill route (`POST /habits/{id}/completions`, `backfillApi`)
lives in `api_routes/backfill.py` instead for the same reason.

⚠️ **Supersede and Correct stay two separate routes on purpose**
(LVTM-0025) -- `POST .../versions` always appends a new Version landing
at the next boundary (`core.allowances.supersede_bound` /
`core.habits.supersede_schedule`); `PATCH .../versions/{id}` always edits
one **in place** (`correct_bound` / `correct_schedule`) and the Best follows
the corrected log (a fold, LVTM-0040). Neither this module nor its callers ever infer which was
meant from the size of the edit -- the UI's own two sheets
(`SupersedeSheet.tsx`, `CorrectSheet.tsx`) are wired to the two distinct
HTTP verbs/paths for exactly this reason.

Both entity kinds get their own path prefix (`/habits`, `/allowances`)
rather than one dynamic `{kind}s` segment, since an Allowance's only
versioned field is its bound and a Habit's is its schedule -- there is
never a `field` ambiguity to resolve once the kind is known from the URL,
which is also why `CorrectPayload` (`versionsApi.ts`) carries no `field` at
all, only `POST`'s `SupersedePayload` does (checked here against the one
legal value for that kind).

A value crosses the wire as a **string** in a kind-specific encoding,
matching what the UI already sends/displays:
- Allowance bound: the scaled integer itself (LVTM-0007), e.g. `"5000"`
  for $50.00 -- `SupersedeSheet`/`CorrectSheet` do the human-decimal
  scaling client-side via `parseAmount`/`formatAmountForInput` before
  this route ever sees it, so this module never re-parses a decimal.
- Habit schedule: the same encoding `core.habits` already stores --
  a comma-joined weekday list (`"0,2,4"`, `core.habits.normalize_weekdays`'s
  own format) for a `weekday_set` Habit, or a bare integer string
  (`"3"`) for an `n_per_week` one. Which encoding applies is read off the
  Habit's own current/targeted Version, never guessed from the string's
  shape -- a comma-shaped `n_per_week` value class of bug (or vice versa)
  is rejected rather than coerced.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api_routes.deps import get_conn, get_today
from core.allowances import bound_versions_for, correct_bound, supersede_bound
from core.habits import (
    ScheduleKind,
    correct_schedule,
    schedule_versions_for,
    supersede_schedule,
)
from core.versions import resolve_as_of

router = APIRouter(tags=["versions"])
allowance_router = APIRouter(prefix="/allowances")
habit_router = APIRouter(prefix="/habits")


class SupersedeRequest(BaseModel):
    field: Literal["bound", "schedule"]
    value: str


class CorrectRequest(BaseModel):
    version_id: int
    value: str


def _parse_scaled_int(value: str) -> int:
    """An Allowance bound's wire value is already the scaled integer
    (LVTM-0007) -- `int(value)` rather than `Unit.parse` a second time,
    since the UI already did that scaling client-side. A stray decimal
    point (e.g. a client sending `"5000.0"`) is accepted only if it
    carries no fractional part; anything else is a 400, never a silent
    round."""
    try:
        return int(value)
    except ValueError:
        pass
    try:
        from decimal import Decimal

        decimal_value = Decimal(value)
    except Exception as exc:  # noqa: BLE001 -- re-raised as a plain ValueError below
        raise ValueError(f"{value!r} is not a valid scaled integer amount") from exc
    if decimal_value != decimal_value.to_integral_value():
        raise ValueError(f"{value!r} is not a whole scaled integer amount")
    return int(decimal_value)


def _current_version_id(rows: list[sqlite3.Row], today: date) -> int:
    try:
        return int(resolve_as_of(rows, today)["id"])
    except ValueError:
        # No version has an effective_from on or before today (should not
        # happen once an entity exists, since its first Version is dated
        # at creation) -- fall back to the most recently appended row
        # rather than a 500.
        return int(rows[-1]["id"])


def _schedule_value_str(row: sqlite3.Row) -> str:
    if ScheduleKind(row["schedule_kind"]) is ScheduleKind.WEEKDAY_SET:
        return str(row["weekdays"])
    return str(row["n_per_week"])


def _parse_schedule_value(kind: ScheduleKind, value: str) -> tuple[list[int] | None, int | None]:
    if kind is ScheduleKind.WEEKDAY_SET:
        try:
            weekdays = [int(w) for w in value.split(",") if w.strip() != ""]
        except ValueError as exc:
            raise ValueError(f"{value!r} is not a valid weekday list") from exc
        if not weekdays:
            raise ValueError("weekday list must not be empty")
        return weekdays, None
    try:
        n_per_week = int(value)
    except ValueError as exc:
        raise ValueError(f"{value!r} is not a valid n_per_week count") from exc
    return None, n_per_week


# ---------------------------------------------------------------------------
# Allowance bound versions
# ---------------------------------------------------------------------------


@allowance_router.get("/{allowance_id}/versions")
def allowance_versions_route(
    allowance_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> list[dict[str, object]]:
    try:
        rows = bound_versions_for(conn, allowance_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    current_id = _current_version_id(rows, today)
    return [
        {
            "id": r["id"],
            "effective_from": r["effective_from"],
            "value": str(r["amount"]),
            "current": r["id"] == current_id,
        }
        for r in rows
    ]


@allowance_router.post("/{allowance_id}/versions", status_code=201)
def allowance_supersede_route(
    allowance_id: int,
    body: SupersedeRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    if body.field != "bound":
        raise HTTPException(
            status_code=400, detail=f"an Allowance's only versioned field is 'bound', got {body.field!r}"
        )
    try:
        new_amount = _parse_scaled_int(body.value)
        supersede_bound(conn, allowance_id, new_amount, today)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    rows = bound_versions_for(conn, allowance_id)
    return {"effective_from": rows[-1]["effective_from"]}


@allowance_router.patch("/{allowance_id}/versions/{version_id}")
def allowance_correct_route(
    allowance_id: int,
    version_id: int,
    body: CorrectRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    if body.version_id != version_id:
        raise HTTPException(
            status_code=400, detail="version_id in the request body must match the URL"
        )
    try:
        new_amount = _parse_scaled_int(body.value)
        correct_bound(conn, allowance_id, version_id, new_amount, today)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}


# ---------------------------------------------------------------------------
# Habit schedule versions
# ---------------------------------------------------------------------------


@habit_router.get("/{habit_id}/versions")
def habit_versions_route(
    habit_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> list[dict[str, object]]:
    try:
        rows = schedule_versions_for(conn, habit_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    current_id = _current_version_id(rows, today)
    return [
        {
            "id": r["id"],
            "effective_from": r["effective_from"],
            "value": _schedule_value_str(r),
            "current": r["id"] == current_id,
        }
        for r in rows
    ]


@habit_router.post("/{habit_id}/versions", status_code=201)
def habit_supersede_route(
    habit_id: int,
    body: SupersedeRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    if body.field != "schedule":
        raise HTTPException(
            status_code=400, detail=f"a Habit's only versioned field is 'schedule', got {body.field!r}"
        )
    try:
        current = schedule_versions_for(conn, habit_id)[-1]
        kind = ScheduleKind(current["schedule_kind"])
        weekdays, n_per_week = _parse_schedule_value(kind, body.value)
        supersede_schedule(conn, habit_id, today, weekdays=weekdays, n_per_week=n_per_week)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    rows = schedule_versions_for(conn, habit_id)
    return {"effective_from": rows[-1]["effective_from"]}


@habit_router.patch("/{habit_id}/versions/{version_id}")
def habit_correct_route(
    habit_id: int,
    version_id: int,
    body: CorrectRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    if body.version_id != version_id:
        raise HTTPException(
            status_code=400, detail="version_id in the request body must match the URL"
        )
    try:
        target = next(
            (r for r in schedule_versions_for(conn, habit_id) if r["id"] == version_id), None
        )
        if target is None:
            raise ValueError(f"schedule version id={version_id} not found for habit {habit_id}")
        kind = ScheduleKind(target["schedule_kind"])
        weekdays, n_per_week = _parse_schedule_value(kind, body.value)
        correct_schedule(conn, habit_id, version_id, today, weekdays=weekdays, n_per_week=n_per_week)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}


router.include_router(allowance_router)
router.include_router(habit_router)
