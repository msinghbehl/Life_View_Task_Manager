"""The review screen's routes for a pending Change set (ticket 167 D5).

⚠️ **No route here approves, and none may** (LVTM-0042). This API has no
authentication, and an agent with a shell can call any route it serves. So
the web reviews, deselects, discards and *asks*: an approval request goes to
the bot, and only a ✅ on that Telegram message approves.
`tests/test_167_change_set_api.py` fails on a route path containing
"approve" or on any module here importing an approver.
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api_routes.deps import get_conn
from core.change_sets.requests import has_live_request, request_approval
from core.change_sets.store import (
    ChangeSet, discard_change_set, get_change_set, pending_change_set, set_line_selected,
)

router = APIRouter(prefix="/change-sets", tags=["change-sets"])


class SelectedBody(BaseModel):
    selected: bool


def _view(conn: sqlite3.Connection, change_set: ChangeSet) -> dict[str, object]:
    return {
        "id": change_set.id,
        "summary": change_set.summary,
        "created_at": change_set.created_at,
        "lines": [
            {
                "position": line.position,
                "kind": line.kind.value,
                "reason": line.reason,
                "reason_source": line.reason_source.value,
                "selected": line.selected,
                "shown_impact": line.shown_impact,
            }
            for line in change_set.lines
        ],
        "approval_requested": has_live_request(conn, change_set),
    }


def _existing(conn: sqlite3.Connection, set_id: int) -> ChangeSet:
    try:
        return get_change_set(conn, set_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/pending")
def pending_route(conn: sqlite3.Connection = Depends(get_conn)) -> dict[str, object] | None:
    change_set = pending_change_set(conn)
    return _view(conn, change_set) if change_set is not None else None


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
    return _view(conn, get_change_set(conn, set_id))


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
