"""`PUT /sessions/{id}/correct` -- the one Correction route (ticket 109;
LVTM-0025/LVTM-0034). Split out of `api_routes/training_sessions.py`
purely to keep that file under this project's ~300-line convention,
mirroring `core/training/session_correction.py`'s own split off
`core/training/session_log.py` -- not an ownership boundary of any kind.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from api_routes.deps import get_conn, get_today
from core.training.session_correction import correct_prescription
from core.training.sessions import get_session_or_raise

router = APIRouter(tags=["training-sessions"])


class CorrectPrescriptionRequest(BaseModel):
    """⚠️ `target_sets`/`rep_lo`/`rep_hi`/`load` are typed `Any`, not
    `int` -- identical reasoning to `api_routes.training_sessions
    .LogSetRequest.reps`/`.load`: a Pydantic `int` field silently coerces
    a JSON `true`/`false` to `1`/`0`, laundering a bool past
    `core.training.slots._validate_prescription`'s own `isinstance(value, bool)`
    guard before it ever runs."""

    model_config = ConfigDict(extra="forbid")

    prescribed_set_id: int
    target_sets: Any
    rep_lo: Any
    rep_hi: Any
    load: Any


@router.put("/sessions/{session_id}/correct")
def correct_prescription_route(
    session_id: int,
    body: CorrectPrescriptionRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    """⚠️ A Correction (LVTM-0025), never an ordinary edit -- see
    `core.training.session_correction.correct_prescription`'s own docstring. A
    client surfacing this must label it as correcting the record, never
    offer it for a Session that was never logged at all (that is a
    Backfill: `POST /sessions` for that date instead)."""
    try:
        get_session_or_raise(conn, session_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        correct_prescription(
            conn,
            session_id,
            body.prescribed_set_id,
            target_sets=body.target_sets,
            rep_lo=body.rep_lo,
            rep_hi=body.rep_hi,
            load=body.load,
            today=today,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}
