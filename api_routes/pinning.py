"""The one write route pinning needs (ticket 27; CONTEXT.md "Pinned").

`pinned` lives on the entity row (`core.pinning`), never on a view -- one
`PATCH` here is the single write that moves an entity first on every
surface it appears on.
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api_routes.deps import get_conn
from core.pinning import PinnableKind, set_pinned

router = APIRouter(prefix="/pinning", tags=["pinning"])


class SetPinnedRequest(BaseModel):
    pinned: bool


@router.patch("/{kind}/{entity_id}")
def set_pinned_route(
    kind: str, entity_id: int, body: SetPinnedRequest, conn: sqlite3.Connection = Depends(get_conn)
) -> dict[str, object]:
    try:
        pinnable_kind = PinnableKind(kind)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"unknown pinnable kind {kind!r}") from exc

    try:
        set_pinned(conn, pinnable_kind, entity_id, body.pinned)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return {"kind": kind, "id": entity_id, "pinned": body.pinned}
