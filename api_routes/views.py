"""View CRUD routes (ticket 27) -- naming/saving a scope that already
works unsaved.

⚠️ These routes never accept a widget list, a widget order or a layout of
any kind (LVTM-0010) -- the request body is exactly `{name, area_ids}`,
the same two things `core.views.create_view` stores. "Save" is naming the
URL/scope the caller is already looking at, never a separate authoring
mode with its own shape.
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api_routes.deps import get_conn
from core.views import (
    create_view,
    delete_view,
    get_view,
    list_views,
    resolve_view_scope,
)

router = APIRouter(prefix="/views", tags=["views"])


class CreateViewRequest(BaseModel):
    name: str
    area_ids: list[int] | None = None


def _serialize_view(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, object]:
    scope = resolve_view_scope(conn, row["id"])
    return {
        "id": row["id"],
        "name": row["name"],
        "all_areas": scope.all_areas,
        "area_ids": sorted(scope.area_ids),
        "created_at": row["created_at"],
    }


@router.post("", status_code=201)
def create_view_route(
    body: CreateViewRequest, conn: sqlite3.Connection = Depends(get_conn)
) -> dict[str, object]:
    try:
        view_id = create_view(conn, body.name, body.area_ids)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _serialize_view(conn, get_view(conn, view_id))  # type: ignore[arg-type]


@router.get("")
def list_views_route(conn: sqlite3.Connection = Depends(get_conn)) -> list[dict[str, object]]:
    return [_serialize_view(conn, row) for row in list_views(conn)]


@router.get("/{view_id}")
def get_view_route(view_id: int, conn: sqlite3.Connection = Depends(get_conn)) -> dict[str, object]:
    row = get_view(conn, view_id)
    if row is None or row["deleted_at"] is not None:
        raise HTTPException(status_code=404, detail=f"view id={view_id} does not exist")
    return _serialize_view(conn, row)


@router.delete("/{view_id}", status_code=204)
def delete_view_route(view_id: int, conn: sqlite3.Connection = Depends(get_conn)) -> None:
    try:
        delete_view(conn, view_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
