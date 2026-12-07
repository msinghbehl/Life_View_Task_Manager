"""Progression suggestion route (ticket 108; LVTM-0033) -- a thin HTTP
layer over `core.training.progression`, matching `api_routes/training_sessions
.py`'s own convention: this module validates nothing about the training
domain itself, only translates `core`'s `ValueError` into 404.

`GET /sessions/{id}/progression` rather than a Slot- or Program-scoped
route: the ticket's surfacing section asks for "the next target, and the
logged sets that produced it" per exercise, and a Session is exactly the
object that already carries both its own frozen `prescribed_set` rows
and the `logged_set` rows that justify each target --
`core.training.progression.session_progression` reads all three directly off the
given `session_id`, so no Program/Card lookup is needed here, and the
same route doubles as a plain historical view for any past, already-
finished Session.

⚠️ No LLM call anywhere on this path -- LVTM-0033's whole point. See
`tests/test_api_progression.py`'s `TestNoLLM` class, which spies on
`clients.openrouter.make_model_caller` (the one place an OpenRouter client
is actually constructed in this codebase) rather than on anything in
this module, since nothing here imports it at all.

`GET /programs/{id}/gains?today=` (ticket 147a, LVTM-0039) is the Gain fold's
read: per exercise on the Program's live Slots, its bar, last Gain, when the
next is due and the next Gain as numbers. `today` defaults to Pacific today.
No UI reads it yet; 147b-d will.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from api_routes.deps import get_conn, get_today
from core.training.gain import program_gains
from core.training.programs import get_live_program_or_raise
from core.training.progression import session_progression
from core.training.sessions import get_session_or_raise

router = APIRouter(tags=["training-progression"])


@router.get("/sessions/{session_id}/progression")
def session_progression_route(
    session_id: int, conn: sqlite3.Connection = Depends(get_conn)
) -> dict[str, object]:
    try:
        get_session_or_raise(conn, session_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return session_progression(conn, session_id)


@router.get("/programs/{program_id}/gains")
def program_gains_route(
    program_id: int,
    today: date | None = Query(default=None),
    conn: sqlite3.Connection = Depends(get_conn),
    pacific_today: date = Depends(get_today),
) -> dict[str, object]:
    try:
        get_live_program_or_raise(conn, program_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    as_of = today or pacific_today
    exercises = program_gains(conn, program_id, as_of)
    return {"program_id": program_id, "today": as_of.isoformat(), "exercises": exercises}
