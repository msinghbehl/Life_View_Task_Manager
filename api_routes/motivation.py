"""`GET /motivation` and `PATCH /motivation/{id}` -- the curation
surface (`web/src/lib/gapApi.ts::motivationApi`).

⚠️ **Known schema gap, flagged rather than papered over.** `MotivationItem`
in `gapApi.ts` declares `tags: string[]` as a *required* field, but
`migrations/0012_motivation.sql` (07 D4's settled schema) has **no tags
column on `motivation` at all** -- 07 D4 never specified tagging, and no
later migration added one. This module does not invent a migration
(migrations are another agent's surface this phase) and does not
fabricate a value: every `GET /motivation` item reports `tags: []`, the
honest empty case, and a `PATCH` that tries to set `tags` is refused
with `501` rather than silently accepted and dropped. Real tagging needs
a schema change (a `tags` column or a `motivation_tag` table) plus a
`core.motivation` write primitive -- both out of scope here. **This is
the single most important remaining-work item from this phase's report.**

Editing a quote's `body`/`caption` has no `core.motivation` write
primitive either -- that module ships `add_quote`/`add_clip`/
`retire_motivation`/the `_shown` fold only, and adding an
`edit_quote`/`edit_caption` primitive means editing an existing `core/`
file, off-limits this phase. The two-column `UPDATE` below is therefore
plain SQL against columns `core.motivation.get_motivation_or_raise`
already reads back -- not a new domain rule. If `core.motivation` grows
a real edit primitive later, this route should call it instead of
writing SQL directly.
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api_routes.deps import get_conn
from core.motivation import (
    get_motivation_or_raise,
    last_shown_on,
    list_live_motivation,
    retire_motivation,
    times_shown,
)

router = APIRouter(prefix="/motivation", tags=["motivation"])


def _serialize(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, object]:
    item: dict[str, object] = {
        "id": row["id"],
        "kind": row["kind"],
        # No backing column -- see module docstring. Always the honest
        # empty list, never fabricated.
        "tags": [],
        "shown_count": times_shown(conn, row["id"]),
        "last_shown_on": last_shown_on(conn, row["id"]),
        "retired": row["retired_at"] is not None,
    }
    if row["kind"] == "clip":
        item["clip_type"] = row["clip_type"]
    else:
        item["text"] = row["body"]
    if row["caption"] is not None:
        item["caption"] = row["caption"]
    if row["telegram_message_link"] is not None:
        item["telegram_message_link"] = row["telegram_message_link"]
    return item


@router.get("")
def list_motivation_route(conn: sqlite3.Connection = Depends(get_conn)) -> list[dict[str, object]]:
    """Every non-retired library item -- retiring removes an item from
    this list without deleting its row (`core.motivation.retire_motivation`
    is a soft state change, LVTM-0002)."""
    return [_serialize(conn, row) for row in list_live_motivation(conn)]


class MotivationPatchRequest(BaseModel):
    retired: bool | None = None
    text: str | None = None
    caption: str | None = None
    tags: list[str] | None = None


@router.patch("/{motivation_id}")
def patch_motivation_route(
    motivation_id: int, body: MotivationPatchRequest, conn: sqlite3.Connection = Depends(get_conn)
) -> dict[str, object]:
    try:
        row = get_motivation_or_raise(conn, motivation_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if body.tags is not None:
        raise HTTPException(
            status_code=501,
            detail=(
                "editing tags is not supported -- the motivation table has no "
                "tags column (migrations/0012_motivation.sql); this is a "
                "documented gap, not a silent no-op"
            ),
        )

    if body.retired is True:
        try:
            retire_motivation(conn, motivation_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    elif body.retired is False:
        raise HTTPException(
            status_code=400, detail="un-retiring a motivation item is not supported"
        )

    if body.text is not None:
        if row["kind"] != "quote":
            raise HTTPException(status_code=400, detail="text applies only to a quote, not a clip")
        conn.execute("UPDATE motivation SET body = ? WHERE id = ?", (body.text, motivation_id))
        conn.commit()

    if body.caption is not None:
        conn.execute("UPDATE motivation SET caption = ? WHERE id = ?", (body.caption, motivation_id))
        conn.commit()

    return {"ok": True}
