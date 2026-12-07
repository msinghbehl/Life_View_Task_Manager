"""Bout routes (ticket 176 D1), thin over `core.training.bouts`, included by
`api_routes/training_sessions.py`.

- `POST /sessions/{id}/bouts` logs into an open Session.
- `POST /sessions/{id}/bouts/backfill` adds to a finished one, its own URL
  for the reason `training_sets.py` gives: the two acts are never inferred
  (LVTM-0025).
- `POST /bouts` logs a standalone Bout; core refuses a future date.
- `GET /bouts?since=` lists live standalone Bouts for the Train page.
- `PUT /bouts/{id}` corrects in place and takes all four measures, as
  `PUT /sets/{id}` takes its triple: `null` clears distance or heart rate,
  and a missing key is a 422, never a silent clear.
- `DELETE /bouts/{id}` voids.

Every measure is `Any` so a JSON `true` reaches core's bool guards. A missing
Session or Bout is a 404, core's `ValueError` a 400.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict

from api_routes.deps import get_conn, get_today
from core.sources import Source
from core.training.bout_reads import standalone_bouts_since
from core.training.bouts import backfill_bout, correct_bout, log_bout, log_standalone_bout, void_bout
from core.training.sessions import get_session_or_raise

router = APIRouter(tags=["training-sessions"])


class SessionBoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prescribed_bout_id: int
    duration_s: Any
    zone: Any
    distance_m: Any = None
    avg_hr: Any = None


class StandaloneBoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exercise_id: int
    performed_on: str
    duration_s: Any
    zone: Any
    distance_m: Any = None
    avg_hr: Any = None


class CorrectBoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    duration_s: Any
    zone: Any
    distance_m: Any
    avg_hr: Any


def _iso(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"{value!r} is not a valid ISO date") from exc


def _require_session(conn: sqlite3.Connection, session_id: int) -> None:
    try:
        get_session_or_raise(conn, session_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _require_bout(conn: sqlite3.Connection, bout_id: int) -> None:
    if conn.execute("SELECT 1 FROM bout WHERE id = ?", (bout_id,)).fetchone() is None:
        raise HTTPException(status_code=404, detail=f"bout id={bout_id} does not exist")


@router.post("/sessions/{session_id}/bouts", status_code=201)
def log_bout_route(
    session_id: int, body: SessionBoutRequest, conn: sqlite3.Connection = Depends(get_conn)
) -> dict[str, object]:
    _require_session(conn, session_id)
    try:
        bout_id = log_bout(conn, session_id, body.prescribed_bout_id, body.duration_s, body.zone,
                           body.distance_m, body.avg_hr, source=Source.WEB)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": bout_id}


@router.post("/sessions/{session_id}/bouts/backfill", status_code=201)
def backfill_bout_route(
    session_id: int,
    body: SessionBoutRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    _require_session(conn, session_id)
    try:
        bout_id = backfill_bout(conn, session_id, body.prescribed_bout_id, body.duration_s, body.zone,
                                body.distance_m, body.avg_hr, source=Source.WEB, today=today)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": bout_id}


@router.post("/bouts", status_code=201)
def log_standalone_bout_route(
    body: StandaloneBoutRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    performed_on = _iso(body.performed_on)
    try:
        bout_id = log_standalone_bout(conn, body.exercise_id, performed_on, body.duration_s, body.zone,
                                      body.distance_m, body.avg_hr, source=Source.WEB, today=today)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": bout_id}


@router.get("/bouts")
def recent_bouts_route(
    since: str = Query(...), conn: sqlite3.Connection = Depends(get_conn)
) -> list[dict[str, object]]:
    return standalone_bouts_since(conn, _iso(since))


@router.put("/bouts/{bout_id}")
def correct_bout_route(
    bout_id: int,
    body: CorrectBoutRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    _require_bout(conn, bout_id)
    try:
        correct_bout(conn, bout_id, duration_s=body.duration_s, zone=body.zone,
                     distance_m=body.distance_m, avg_hr=body.avg_hr, today=today)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}


@router.delete("/bouts/{bout_id}", status_code=204)
def void_bout_route(
    bout_id: int, conn: sqlite3.Connection = Depends(get_conn), today: date = Depends(get_today)
) -> Response:
    _require_bout(conn, bout_id)
    try:
        void_bout(conn, bout_id, today=today)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(status_code=204)
