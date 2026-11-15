"""Session lifecycle routes (ticket 107c) -- the act itself. A thin HTTP
layer over `core.training.sessions`/`core.training.session_log`/`core.training.ring`, which already
own every rule (D2/D4): this module validates nothing about the training
domain itself, only translates `core`'s `ValueError` into 400 and a
missing id into 404.

⚠️ **`GET /sessions/today` never opens a Session.** It runs the exact
"is there already an open Session for this Program today" query
`core.training.sessions.open_session` itself runs before ever inserting a row
(mirrored here rather than imported, since that helper is private
-- `_open_session_for_day` -- to `core.training.sessions`, an internal detail of
`open_session`'s own idempotency, not a read model this route should
reach into). If none exists, this route previews the ring's next Card
via `core.training.ring.next_card` and that Card's live Slots -- a preview is a
pure read, so nothing is written.

⚠️ **`reps`/`load`/`rir` are typed `Any`, deliberately -- never `int`.**
Pydantic's `int` field silently coerces a JSON `true`/`false` to the
Python int `1`/`0`, laundering a bool past `core.training.session_log
._validate_reps_and_load`'s own `isinstance(value, bool)` guard before it
ever runs. See `api_routes/training_slots.py`'s module docstring for the
full argument -- identical reasoning, same fields, a different table.

⚠️ **`source=Source.WEB` is passed explicitly to every event writer**
(`open_session`, `log_set`) -- both take `source` keyword-only with no
default, so an omission here would be a `TypeError` at the call site,
never a silently-defaulted row.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict

from api_routes.deps import get_conn, get_today
from api_routes.training_sets import router as sets_router
from api_routes.training_slots import _slot_summary
from core.training.bodyweight import is_bodyweight
from core.training.exercises import get_exercise_or_raise, is_timed
from core.training.programs import get_program_or_raise
from core.training.prescription import next_prescription
from core.training.ring import next_card
from core.training.session_log import log_set, session_detail
from core.training.sessions import finish_session, get_session_or_raise, open_session, void_session
from core.training.slots import live_slots_for_card
from core.training.warmup import session_warmups
from core.sources import Source

router = APIRouter(tags=["training-sessions"])
router.include_router(sets_router)


class OpenSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    program_id: int


class LogSetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prescribed_set_id: int
    reps: Any
    load: Any
    rir: Any = None


def _row_dict(row: sqlite3.Row) -> dict[str, object]:
    return dict(row)


def _prescribed_set_json(
    conn: sqlite3.Connection, session: sqlite3.Row, prescribed_set: sqlite3.Row
) -> dict[str, object]:
    """Ticket 144 (D3): the frozen line plus which load 0 means, a fold.
    Ticket 155: and whether its `reps` are seconds held."""
    bodyweight = is_bodyweight(
        conn,
        program_id=session["program_id"],
        exercise_id=prescribed_set["exercise_id"],
        load=prescribed_set["load"],
        session_id=session["id"],
    )
    timed = is_timed(get_exercise_or_raise(conn, prescribed_set["exercise_id"]))
    return {**_row_dict(prescribed_set), "bodyweight": bodyweight, "timed": timed}


def _session_detail_json(conn: sqlite3.Connection, detail: dict[str, object]) -> dict[str, object]:
    exercises = detail["exercises"]
    assert isinstance(exercises, list)
    warmups = session_warmups(conn, detail["session"]["id"])  # type: ignore[index]
    return {
        "session": _row_dict(detail["session"]),  # type: ignore[arg-type]
        "exercises": [
            {
                "prescribed_set": _prescribed_set_json(
                    conn, detail["session"], exercise["prescribed_set"]  # type: ignore[arg-type]
                ),
                "logged_sets": [_row_dict(s) for s in exercise["logged_sets"]],
                "warmups": warmups.get(exercise["prescribed_set"]["id"], []),  # type: ignore[index]
            }
            for exercise in exercises
        ],
        "prescribed_sets": detail["prescribed_sets"],
        "logged_sets": detail["logged_sets"],
    }


def _open_session_id_for_today(
    conn: sqlite3.Connection, program_id: int, today: date
) -> int | None:
    """Mirrors `core.training.sessions._open_session_for_day`'s own query exactly
    -- that helper is private to `open_session`'s idempotency check, not
    a read model this route reaches into. A pure `SELECT`, no write."""
    row = conn.execute(
        "SELECT id FROM session WHERE program_id = ? AND occurred_on = ? "
        "AND finished_at IS NULL AND deleted_at IS NULL",
        (program_id, today.isoformat()),
    ).fetchone()
    return int(row["id"]) if row is not None else None


def _previewed_slot_summary(
    conn: sqlite3.Connection, program_id: int, slot: sqlite3.Row
) -> dict[str, object]:
    """Ticket 129 (D5): the preview shows the prescription the next Session
    opens at (`next_prescription`), with the same keys as `_slot_summary`,
    so what you preview is what `POST /sessions` freezes. Ticket 144 adds
    `bodyweight` for that load, and ticket 155 `timed`."""
    summary = _slot_summary(slot)
    opens_at = next_prescription(conn, slot)
    summary.update({key: opens_at[key] for key in ("target_sets", "rep_lo", "rep_hi", "load")})
    summary["bodyweight"] = is_bodyweight(
        conn, program_id=program_id, exercise_id=slot["exercise_id"], load=opens_at["load"]
    )
    summary["timed"] = is_timed(get_exercise_or_raise(conn, slot["exercise_id"]))
    return summary


@router.get("/sessions/today")
def get_today_session_route(
    program_id: int = Query(...),
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    try:
        get_program_or_raise(conn, program_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    existing_id = _open_session_id_for_today(conn, program_id, today)
    if existing_id is not None:
        detail = session_detail(conn, existing_id)
        return {"status": "open", "session": _session_detail_json(conn, detail)}

    try:
        card = next_card(conn, program_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    slots = live_slots_for_card(conn, card["id"])
    return {
        "status": "preview",
        "card": {"id": card["id"], "name": card["name"], "position": card["position"]},
        "slots": [_previewed_slot_summary(conn, program_id, slot) for slot in slots],
    }


@router.post("/sessions")
def open_session_route(
    body: OpenSessionRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    try:
        get_program_or_raise(conn, body.program_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        session_id = open_session(conn, body.program_id, today, source=Source.WEB)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": session_id}


@router.get("/sessions/{session_id}")
def get_session_route(
    session_id: int, conn: sqlite3.Connection = Depends(get_conn)
) -> dict[str, object]:
    try:
        get_session_or_raise(conn, session_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _session_detail_json(conn, session_detail(conn, session_id))


@router.get("/sessions")
def list_sessions_route(
    program_id: int | None = Query(default=None),
    from_: str | None = Query(default=None, alias="from"),
    to: str | None = Query(default=None),
    conn: sqlite3.Connection = Depends(get_conn),
) -> list[dict[str, object]]:
    """A plain filtered read over `session_live` -- no `core` function
    returns this shape today, and adding one would be a new read model in
    a phase explicitly scoped to add no new `core` rule. Mirrors
    `api_routes/coaching.py`'s own precedent for exactly this situation:
    "a genuine read model, not a new domain rule.\""""
    query = "SELECT * FROM session_live WHERE 1 = 1"
    params: list[object] = []
    if program_id is not None:
        query += " AND program_id = ?"
        params.append(program_id)
    if from_ is not None:
        try:
            params.append(date.fromisoformat(from_).isoformat())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"{from_!r} is not a valid ISO date") from exc
        query += " AND occurred_on >= ?"
    if to is not None:
        try:
            params.append(date.fromisoformat(to).isoformat())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"{to!r} is not a valid ISO date") from exc
        query += " AND occurred_on <= ?"
    query += " ORDER BY occurred_on DESC, id DESC"
    rows = conn.execute(query, params).fetchall()
    return [_row_dict(row) for row in rows]


@router.post("/sessions/{session_id}/sets", status_code=201)
def log_set_route(
    session_id: int,
    body: LogSetRequest,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, object]:
    try:
        get_session_or_raise(conn, session_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        logged_set_id = log_set(
            conn,
            session_id,
            body.prescribed_set_id,
            body.reps,
            body.load,
            source=Source.WEB,
            rir=body.rir,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": logged_set_id}


@router.post("/sessions/{session_id}/finish")
def finish_session_route(
    session_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    try:
        get_session_or_raise(conn, session_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        finish_session(conn, session_id, today=today)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}


@router.delete("/sessions/{session_id}", status_code=204)
def void_session_route(
    session_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> Response:
    try:
        get_session_or_raise(conn, session_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        void_session(conn, session_id, today=today)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(status_code=204)
