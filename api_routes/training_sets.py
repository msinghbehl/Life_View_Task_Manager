"""`DELETE /sets/{id}` (void), `PUT /sets/{id}` (correct) and
`POST /sessions/{id}/sets/backfill` (add), split out of
`api_routes/training_sessions.py` (included there) to keep both under this
project's ~300-line convention.

The first two are Corrections (LVTM-0025) that work on a finished Session. `PUT`
voids the wrong row and answers the replacement's id (ticket 140); its body is
a whitelist (`extra="forbid"`: an unknown key is a 422, never dropped) and
`reps`/`load`/`rir` are `Any` so a JSON `true` reaches core's bool guards
instead of being coerced to `1`. All three are required: `rir: null` says
"no effort", and a missing key must not silently clear one.

⚠️ **Backfill is its own route, not `POST /sessions/{id}/sets` routed by the
Session's state** (ticket 149). LVTM-0025 says the two acts stay visibly
separate and are never inferred: if one URL did both, a stale page logging
into a Session someone else just finished would silently become a Backfill and
raise a closed day. Here an open Session is a 400 ("log it normally") and the
caller has to mean it. Same body as `log_set`'s, `extra="forbid"`, the three
amounts `Any` so a JSON `true` reaches core's bool guards.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict

from api_routes.deps import get_conn, get_today
from core.sources import Source
from core.training.session_backfill import backfill_set
from core.training.session_correction import correct_set
from core.training.session_log import void_set
from core.training.sessions import get_session_or_raise

router = APIRouter(tags=["training-sessions"])


class CorrectSetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reps: Any
    load: Any
    rir: Any


class BackfillSetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prescribed_set_id: int
    reps: Any
    load: Any
    rir: Any = None


def _session_id_of_set(conn: sqlite3.Connection, logged_set_id: int) -> int:
    row = conn.execute("SELECT session_id FROM logged_set WHERE id = ?", (logged_set_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"logged_set id={logged_set_id} does not exist")
    return int(row["session_id"])


@router.delete("/sets/{logged_set_id}", status_code=204)
def void_set_route(
    logged_set_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> Response:
    session_id = _session_id_of_set(conn, logged_set_id)
    try:
        void_set(conn, session_id, logged_set_id, today=today)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(status_code=204)


@router.put("/sets/{logged_set_id}")
def correct_set_route(
    logged_set_id: int,
    body: CorrectSetRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    session_id = _session_id_of_set(conn, logged_set_id)
    try:
        new_id = correct_set(
            conn, session_id, logged_set_id,
            reps=body.reps, load=body.load, rir=body.rir, today=today, source=Source.WEB,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": new_id}


@router.post("/sessions/{session_id}/sets/backfill", status_code=201)
def backfill_set_route(
    session_id: int,
    body: BackfillSetRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    try:
        get_session_or_raise(conn, session_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        new_id = backfill_set(
            conn, session_id, body.prescribed_set_id, body.reps, body.load,
            rir=body.rir, source=Source.WEB, today=today,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": new_id}
