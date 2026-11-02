"""`POST /sweep/preview`, `/sweep/apply`, `/sweep/undo` -- the Sweep bulk
re-tag routes (ticket 18 D2; 05 D7). The web UI already exists and calls
exactly this contract --
`web/src/components/curation/SweepPreview.tsx`/`web/src/lib/curationApi.ts
::sweepApi` -- this file and `core/sweep.py`/`core/sweep_apply.py` are
what makes it real.

`batch_id` crosses the wire as a string (matching `curationApi.ts`'s own
`SweepPreviewResponse`/`sweepApi.apply`/`sweepApi.undo` typings) but is
stored as a plain `INTEGER PRIMARY KEY AUTOINCREMENT` internally, per
this project's own convention -- `_parse_batch_id` is the one seam
between the two.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from api_routes.deps import get_conn, get_today
from core.sweep import preview_sweep
from core.sweep_apply import apply_sweep, undo_sweep

router = APIRouter(prefix="/sweep", tags=["sweep"])


class SweepPreviewRequest(BaseModel):
    to_area_id: int


class SweepApplyRequest(BaseModel):
    batch_id: str
    # ⚠️ Opt-IN, per item: these are the `sweep_batch_item` ids the human
    # actually ticked. Anything absent stays put. Replaced a per-group
    # exclusion list -- see `core.sweep_apply.apply_sweep` for why a
    # group-level accept was unsafe given how noisy substring matching is.
    selected_item_ids: list[int] = Field(default_factory=list)


class SweepUndoRequest(BaseModel):
    batch_id: str


def _parse_batch_id(raw: str) -> int:
    try:
        return int(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"invalid batch_id {raw!r}") from exc


@router.post("/preview")
def preview_sweep_route(
    body: SweepPreviewRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    try:
        result = preview_sweep(conn, body.to_area_id, today)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "batch_id": str(result.batch_id),
        "total_items": result.total_items,
        "total_xp": result.total_xp,
        # LVTM-0012: an XP figure is only permitted alongside the date it
        # grew from. The UI must render this next to every number below.
        "since": result.since.isoformat(),
        "groups": [
            {
                "from_area_id": group.from_area_id,
                "from_area_name": group.from_area_name,
                "to_area_id": group.to_area_id,
                "to_area_name": group.to_area_name,
                "count": group.count,
                "xp": group.xp,
                "items": [
                    {"id": item.id, "name": item.name, "xp": item.xp} for item in group.items
                ],
            }
            for group in result.groups
        ],
    }


@router.post("/apply")
def apply_sweep_route(
    body: SweepApplyRequest, conn: sqlite3.Connection = Depends(get_conn)
) -> dict[str, int]:
    batch_id = _parse_batch_id(body.batch_id)
    try:
        return apply_sweep(conn, batch_id, body.selected_item_ids)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/undo")
def undo_sweep_route(
    body: SweepUndoRequest, conn: sqlite3.Connection = Depends(get_conn)
) -> dict[str, bool]:
    batch_id = _parse_batch_id(body.batch_id)
    try:
        undo_sweep(conn, batch_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"ok": True}
