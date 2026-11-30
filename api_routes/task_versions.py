"""Task due-date versioning routes (mirrors allowance.bound and habit.schedule
routes from api_routes/versions.py). Kept separate purely to stay under this
project's ~300-line convention on api_routes/versions.py.

⚠️ **Supersede and Correct stay two separate routes on purpose** (LVTM-0025) --
`POST /tasks/{id}/due-dates` always appends a new Version landing at the next
boundary; `PATCH /tasks/{id}/due-dates/{version_id}` always edits one **in place**
and may lower the Level (a fold, LVTM-0040). Neither this module nor its callers ever infer
which was meant from the size of the edit.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api_routes.deps import get_conn, get_today

router = APIRouter(prefix="/tasks", tags=["versions"])


def _due_date_value_str(row: sqlite3.Row) -> str:
    """Extract the due_date value as a string for JSON response."""
    return str(row["due_date"]) if row["due_date"] is not None else "null"


def _current_version_id(rows: list[sqlite3.Row], today: date) -> int:
    """Find the current version id as of today."""
    from core.versions import resolve_as_of

    try:
        return int(resolve_as_of(rows, today)["id"])
    except ValueError:
        # No version has an effective_from on or before today (should not
        # happen once an entity exists, since its first Version is dated
        # at creation) -- fall back to the most recently appended row
        # rather than a 500.
        return int(rows[-1]["id"])


@router.get("/{task_id}/due-dates")
def task_due_dates_route(
    task_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> list[dict[str, object]]:
    """List all due-date versions for a Task."""
    from core.task_due_dates import due_date_versions_for

    try:
        rows = due_date_versions_for(conn, task_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if not rows:
        return []

    current_id = _current_version_id(rows, today)
    return [
        {
            "id": r["id"],
            "effective_from": r["effective_from"],
            "value": _due_date_value_str(r),
            "current": r["id"] == current_id,
        }
        for r in rows
    ]


class TaskDueDateSupersede(BaseModel):
    """POST body for superseding (appending) a due-date version."""
    due_date: str | None = None


@router.post("/{task_id}/due-dates", status_code=201)
def task_due_dates_supersede_route(
    task_id: int,
    body: TaskDueDateSupersede,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    """Supersede (append) a due-date version -- lands at next-day boundary."""
    from core.task_due_dates import establish_or_supersede_due_date, due_date_versions_for

    try:
        establish_or_supersede_due_date(conn, task_id, body.due_date, today)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    rows = due_date_versions_for(conn, task_id)
    return {"effective_from": rows[-1]["effective_from"]}


class TaskDueDateCorrect(BaseModel):
    """PATCH body for correcting (editing in place) a due-date version."""
    version_id: int
    due_date: str | None = None


@router.patch("/{task_id}/due-dates/{version_id}")
def task_due_dates_correct_route(
    task_id: int,
    version_id: int,
    body: TaskDueDateCorrect,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    """Correct (edit in place) a due-date version."""
    from core.task_due_dates import correct_due_date

    if body.version_id != version_id:
        raise HTTPException(
            status_code=400, detail="version_id in the request body must match the URL"
        )
    try:
        correct_due_date(conn, task_id, version_id, body.due_date, today)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}
