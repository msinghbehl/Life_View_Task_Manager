"""`GET /exercises`, `GET /exercises/{id}` -- the read-only Exercise
library surface (ticket 107c). The library itself is seeded by
`scripts/exercises.py import` (ticket 107a), never by HTTP -- this
module adds no write path at all, matching the ticket's own "Exercises
(read-only -- the library is seeded by script, not by HTTP)" heading.

⚠️ 584 live strength rows is too many to hand a phone unbounded, so the
list route is paginated (`limit`/`offset`, capped at `_MAX_LIMIT`). An
off-list `muscle`/`equipment` is `core.training.exercises.list_live_exercises`'s
own `ValueError` (it already names the legal values), surfaced here as a
400 rather than re-validated a second time (D4: validation happens in
`core`, not the route).
"""
from __future__ import annotations

import json
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from api_routes.deps import get_conn
from core.training.exercise_search import rank
from core.training.exercises import (
    get_exercise_or_raise,
    is_timed,
    list_live_exercises,
    muscles_for,
)

router = APIRouter(prefix="/exercises", tags=["exercises"])

_DEFAULT_LIMIT = 50
_MAX_LIMIT = 200


def _exercise_summary(row: sqlite3.Row) -> dict[str, object]:
    return {
        "id": row["id"],
        "slug": row["slug"],
        "name": row["name"],
        "force": row["force"],
        "mechanic": row["mechanic"],
        "equipment": row["equipment"],
        "level": row["level"],
        "timed": is_timed(row),
    }


@router.get("")
def list_exercises_route(
    muscle: str | None = Query(default=None),
    equipment: str | None = Query(default=None),
    kind: str = Query(default="strength"),
    q: str | None = Query(default=None),
    limit: int = Query(default=_DEFAULT_LIMIT, ge=1, le=_MAX_LIMIT),
    offset: int = Query(default=0, ge=0),
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, object]:
    """`q` is a words-not-letters name search (`core.training.exercise_search`,
    ticket 154), applied after `core`'s own muscle/equipment filtering. It
    also orders the list best match first, so `total`, `limit` and `offset`
    all count over the ranked list. A `q` with no usable word filters
    nothing. `kind` defaults to strength (ticket 175 D4); the cardio
    picker asks for `kind=cardio` (176 D2)."""
    try:
        rows = list_live_exercises(conn, muscle=muscle, equipment=equipment, kind=kind)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if q:
        rows = rank(rows, q)

    total = len(rows)
    page = rows[offset : offset + limit]
    return {
        "items": [_exercise_summary(row) for row in page],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/{exercise_id}")
def get_exercise_route(
    exercise_id: int, conn: sqlite3.Connection = Depends(get_conn)
) -> dict[str, object]:
    """The detail ticket 111 will render: cues, images, muscles by role,
    the mechanical facts. Returns a soft-deleted exercise too (with
    `deleted: true`) rather than 404ing it -- a past Session's frozen
    `prescribed_set` may still point at a retired exercise and needs a
    name to render, exactly the reasoning `core.training.exercises.delete_exercise`
    itself documents for never touching `prescribed_set`."""
    try:
        row = get_exercise_or_raise(conn, exercise_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return {
        **_exercise_summary(row),
        "cues": json.loads(row["cues_json"]) if row["cues_json"] else [],
        "images": json.loads(row["images_json"]) if row["images_json"] else [],
        "demo_url": row["demo_url"],
        "muscles": muscles_for(conn, exercise_id),
        "deleted": row["deleted_at"] is not None,
    }
