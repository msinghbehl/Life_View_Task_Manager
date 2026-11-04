"""Link and unlink a Habit, Allowance or Task to a Goal from the web
(LVTM-0009: the web configures; LVTM-0019: a Goal absorbs what serves it).

Linking crosses Areas freely -- a gym Habit may serve a finance Goal --
so nothing here compares the entity's Area with the Goal's.

⚠️ A write that changes nothing never answers `{"ok": true}`: linking an
already-linked pair is a 409 and unlinking a non-link is a 404. A caller
that sends the same save twice must be told the second one did nothing.

⚠️ `entity_kind` is a whitelist of the three kinds a person links from the
UI. A Task must be a live Task: a deleted or promoted one is a 404 and an
Idea or Note a 400. A Done Task IS linkable -- finished work still serves
the Goal, and it counts at the Task-share rung.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api_routes.deps import get_conn
from core.goal_progress import (
    AlreadyLinkedError,
    LinkedKind,
    NotLinkableError,
    NotLinkedError,
    link_to_goal,
    unlink_from_goal,
)

# No prefix: mounted under `/goals` by `api_routes/goals_overdue.py`.
router = APIRouter(tags=["goals"])

_LINKABLE = {
    "habit": LinkedKind.HABIT,
    "allowance": LinkedKind.ALLOWANCE,
    "task": LinkedKind.TASK,
}


class LinkRequest(BaseModel):
    # `Any`, not `str`/`int`: a narrow annotation makes the framework reject
    # a wrong-typed value before the refusal below can explain itself.
    entity_kind: Any
    entity_id: Any


def _kind(raw: object) -> LinkedKind:
    if not isinstance(raw, str) or raw not in _LINKABLE:
        raise HTTPException(
            status_code=400,
            detail=f"entity_kind must be one of {sorted(_LINKABLE)}, got {raw!r}",
        )
    return _LINKABLE[raw]


def _entity_id(raw: object) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int) or raw < 1:
        raise HTTPException(status_code=400, detail=f"entity_id must be a positive integer, got {raw!r}")
    return raw


@router.post("/{goal_id}/links", status_code=201)
def link_route(
    goal_id: int, body: LinkRequest, conn: sqlite3.Connection = Depends(get_conn)
) -> dict[str, object]:
    kind = _kind(body.entity_kind)
    entity_id = _entity_id(body.entity_id)
    try:
        link_id = link_to_goal(conn, goal_id, kind, entity_id)
    except AlreadyLinkedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except NotLinkableError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"link_id": link_id, "goal_id": goal_id, "entity_kind": kind.value, "entity_id": entity_id}


@router.delete("/{goal_id}/links/{entity_kind}/{entity_id}")
def unlink_route(
    goal_id: int, entity_kind: str, entity_id: int, conn: sqlite3.Connection = Depends(get_conn)
) -> dict[str, object]:
    kind = _kind(entity_kind)
    try:
        unlink_from_goal(conn, goal_id, kind, entity_id)
    except NotLinkedError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"goal_id": goal_id, "entity_kind": kind.value, "entity_id": entity_id, "unlinked": True}
