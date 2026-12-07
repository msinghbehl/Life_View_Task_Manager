"""The review screen's routes for a pending Change set (ticket 167 D5), and
the agent's read, kinds and propose routes its MCP server calls (ticket 168).

⚠️ **No route here approves, and none may** (LVTM-0042). This API has no
authentication, and an agent with a shell can call any route it serves. So
the web reviews, deselects, discards and *asks*: an approval request goes to
the bot, and only a ✅ on that Telegram message approves.
`tests/test_167_change_set_api.py` fails on a route path containing
"approve" or on any module here importing an approver.
"""
from __future__ import annotations

import sqlite3

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from api_routes.deps import get_conn, get_today
from core.change_sets.context import agent_context, pending_view, standing_facts_view
from core.change_sets.kinds import line_kinds
from core.change_sets.program_context import search_exercises
from core.change_sets.requests import request_approval
from core.change_sets.store import (
    ChangeSet, ChangeSetRefused, ProposedLine, discard_change_set, get_change_set,
    pending_change_set, propose_change_set, set_line_selected,
)
from core.reshapes import open_reshapes

router = APIRouter(prefix="/change-sets", tags=["change-sets"])


class SelectedBody(BaseModel):
    selected: bool


class ProposedLineBody(BaseModel):
    kind: str
    payload: dict[str, Any]
    reason: str
    reason_source: str
    reason_fact_id: int | None = None


class ProposeBody(BaseModel):
    summary: str
    lines: list[ProposedLineBody]


def _existing(conn: sqlite3.Connection, set_id: int) -> ChangeSet:
    try:
        return get_change_set(conn, set_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/context")
def context_route(
    conn: sqlite3.Connection = Depends(get_conn), today: date = Depends(get_today)
) -> dict[str, Any]:
    return agent_context(conn, today)


@router.get("/kinds")
def kinds_route() -> dict[str, Any]:
    return line_kinds()


@router.get("/exercises")
def exercises_route(
    q: str, kind: Literal["strength", "cardio"] = "strength", conn: sqlite3.Connection = Depends(get_conn),
) -> list[dict[str, Any]]:
    """Exercises for a Program line, best match first (ticket 172 D4), of one
    kind, strength by default (179 D5)."""
    return search_exercises(conn, q, kind)


@router.get("/standing-facts")
def standing_facts_route(conn: sqlite3.Connection = Depends(get_conn)) -> list[dict[str, Any]]:
    """The live Standing facts, read-only: retiring one is a Change set line."""
    return standing_facts_view(conn)


@router.get("/reshapes")
def reshapes_route(
    conn: sqlite3.Connection = Depends(get_conn), today: date = Depends(get_today)
) -> list[dict[str, Any]]:
    """Every open Re-shape, pushed or not: the Inbox shows what is open."""
    return [reshape.view() for reshape in open_reshapes(conn, today)]


@router.post("", status_code=201, response_model=None)
def propose_route(
    body: ProposeBody, conn: sqlite3.Connection = Depends(get_conn), today: date = Depends(get_today)
) -> dict[str, Any] | JSONResponse:
    """A proposal (166 D6), never an approval: it stores the set pending."""
    lines = [
        ProposedLine(line.kind, line.payload, line.reason, line.reason_source, line.reason_fact_id)
        for line in body.lines
    ]
    try:
        set_id = propose_change_set(conn, body.summary, lines, today)
    except ChangeSetRefused as exc:
        return JSONResponse(status_code=422, content={"position": exc.position, "message": exc.message})
    shown = get_change_set(conn, set_id).lines
    return {"id": set_id, "lines": [{"position": line.position, "shown_impact": line.shown_impact} for line in shown]}


@router.get("/pending")
def pending_route(conn: sqlite3.Connection = Depends(get_conn)) -> dict[str, object] | None:
    change_set = pending_change_set(conn)
    return pending_view(conn, change_set) if change_set is not None else None


@router.put("/{set_id}/lines/{position}/selected")
def select_line_route(
    set_id: int, position: int, body: SelectedBody, conn: sqlite3.Connection = Depends(get_conn)
) -> dict[str, object]:
    change_set = _existing(conn, set_id)
    if all(line.position != position for line in change_set.lines):
        raise HTTPException(status_code=404, detail=f"Change set id={set_id} has no line {position}")
    try:
        set_line_selected(conn, set_id, position, body.selected)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return pending_view(conn, get_change_set(conn, set_id))


@router.post("/{set_id}/approval-request", status_code=202)
def approval_request_route(set_id: int, conn: sqlite3.Connection = Depends(get_conn)) -> dict[str, int]:
    _existing(conn, set_id)
    try:
        return {"request_id": request_approval(conn, set_id)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{set_id}/discard")
def discard_route(set_id: int, conn: sqlite3.Connection = Depends(get_conn)) -> dict[str, bool]:
    _existing(conn, set_id)
    try:
        discard_change_set(conn, set_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}
