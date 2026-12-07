"""`PUT /sessions/{id}/correct` -- the prescription Correction route (ticket 109;
LVTM-0025/LVTM-0034) -- and `POST /sessions/{id}/swap`, which swaps an
exercise for good or just this Session (tickets 150, 152; a Correction on a
finished Session). Split out of `api_routes/training_sessions.py`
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
from core.training.slot_swap import SwapConflict, swap_exercise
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


class SwapExerciseRequest(BaseModel):
    """Both ids are `Any` so a JSON `true` reaches `swap_exercise`'s own
    refusal instead of being coerced to id 1 and swapping to exercise 1.
    `for_good` is `Any` and defaults to `None` for the same reason: a missing
    or non-bool scope reaches the refusal as a 400, never a guessed scope."""

    model_config = ConfigDict(extra="forbid")

    prescribed_set_id: Any
    exercise_id: Any
    for_good: Any = None


@router.post("/sessions/{session_id}/swap")
def swap_exercise_route(
    session_id: int,
    body: SwapExerciseRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    """409 when the Session or the Card already has the new exercise, 400
    for a bad request. `slot_id` is `null` for a just-this-Session swap."""
    try:
        get_session_or_raise(conn, session_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        slot_id = swap_exercise(
            conn,
            session_id,
            body.prescribed_set_id,
            body.exercise_id,
            for_good=body.for_good,
            today=today,
        )
    except SwapConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "slot_id": slot_id,
        "prescribed_set_id": body.prescribed_set_id,
        "exercise_id": body.exercise_id,
    }
