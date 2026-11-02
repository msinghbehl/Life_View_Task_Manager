"""`GET /coaching-notes` -- the cross-period archive
(`web/src/lib/economyApi.ts::coachingApi.archive`).

`core.coaching_note` only exposes per-period reads
(`all_coaching_notes_for`/`latest_coaching_note_for`) -- the archive
screen needs every note across *every* `period_key` at once, newest
first, with `current` marking the latest row per `period_key` ("latest
by created_at is current", CONTEXT.md "Coaching note"). No existing
`core` function returns that shape, and adding one means editing an
existing `core/` file (off-limits this phase, per this ticket's scope --
another agent may be touching `core/` concurrently), so the small
cross-period query lives here instead. It is a genuine read model, not a
new domain rule: it only re-applies `core.coaching_note`'s own settled
"latest by created_at is current" rule across every `period_key` at
once instead of one at a time.
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends

from api_routes.deps import get_conn

router = APIRouter(prefix="/coaching-notes", tags=["coaching"])


@router.get("")
def list_coaching_archive_route(conn: sqlite3.Connection = Depends(get_conn)) -> list[dict[str, object]]:
    # Newest first, overall -- not grouped by period_key. Walking the
    # rows in this order and marking the *first* occurrence of each
    # period_key as `current` is exactly "latest by created_at is
    # current" applied per period, without a second query per key.
    rows = conn.execute(
        "SELECT * FROM coaching_note ORDER BY created_at DESC, id DESC"
    ).fetchall()

    seen_periods: set[str] = set()
    items: list[dict[str, object]] = []
    for row in rows:
        period_key = row["period_key"]
        is_current = period_key not in seen_periods
        seen_periods.add(period_key)
        items.append(
            {
                "id": row["id"],
                "period_key": period_key,
                "body": row["body"],
                "created_at": row["created_at"],
                "current": is_current,
            }
        )
    return items
