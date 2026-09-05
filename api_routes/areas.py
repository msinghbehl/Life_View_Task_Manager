"""`GET /areas` -- closes a documented gap from ticket 28: every one of
the nine phase-6 widgets returns a bare `area_id` with no name, so the
web UI's area pickers (`useAreas`, `CreateEntityForm`) had nothing real
to call (see `web/src/lib/gapApi.ts`'s own docstring).

`Unsorted` is excluded -- it is machine-reachable only
(`core.areas.validate_area_id`'s own rule) and must never appear in a
hand-facing picker.
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends

from api_routes.deps import get_conn
from core.areas import list_live_areas

router = APIRouter(prefix="/areas", tags=["areas"])


@router.get("")
def list_areas_route(conn: sqlite3.Connection = Depends(get_conn)) -> list[dict[str, object]]:
    rows = [row for row in list_live_areas(conn) if not row["is_unsorted"]]
    rows.sort(key=lambda row: (not row["pinned"], row["id"]))
    return [{"id": row["id"], "name": row["label"], "pinned": bool(row["pinned"])} for row in rows]
