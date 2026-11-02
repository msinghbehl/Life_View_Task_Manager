"""`GET /exercises/unavailable`, `PATCH /exercises/{id}/availability`
(ticket 123) -- a thin layer over `core.training.exercise_availability`.

⚠️ Registered BEFORE `training_exercises_router` in `api.py`: that router's
`GET /exercises/{exercise_id}` is int-typed, so `/exercises/unavailable`
would 422 against it if it matched first.

404 before 400: an unknown exercise id is 404 (existence checked first via
`get_exercise_or_raise`); a refused write is 400. ⚠️ A no-op (already in the
requested state, same note) is a 400, never `{"ok": true}` (CLAUDE.md) --
`core` returns False, the route refuses. `unavailable` and `note` are typed
`Any` so a wrong-typed value reaches `core`/this route's own refusal rather
than Pydantic's coercion; `extra="forbid"` rejects any other field.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from api_routes.deps import get_conn, get_today
from core.training.exercise_availability import list_unavailable, mark_available, mark_unavailable
from core.training.exercises import get_exercise_or_raise

router = APIRouter(prefix="/exercises", tags=["training-availability"])


class SetAvailabilityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    unavailable: Any
    note: Any = None


@router.get("/unavailable")
def list_unavailable_route(conn: sqlite3.Connection = Depends(get_conn)) -> list[dict[str, object]]:
    return [
        {
            "exercise_id": r["exercise_id"],
            "name": r["name"],
            "equipment": r["equipment"],
            "noted_on": r["noted_on"],
            "note": r["note"],
        }
        for r in list_unavailable(conn)
    ]


@router.patch("/{exercise_id}/availability")
def set_availability_route(
    exercise_id: int,
    body: SetAvailabilityRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    try:
        get_exercise_or_raise(conn, exercise_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if not isinstance(body.unavailable, bool):
        raise HTTPException(status_code=400, detail="unavailable must be true or false")
    try:
        if body.unavailable:
            changed = mark_unavailable(conn, exercise_id, today=today, note=body.note)
        else:
            changed = mark_available(conn, exercise_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not changed:
        state = "unavailable" if body.unavailable else "available"
        raise HTTPException(status_code=400, detail=f"exercise {exercise_id} is already marked {state}")
    return {"exercise_id": exercise_id, "unavailable": body.unavailable}
