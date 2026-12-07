"""`FilteredList` and `QueueCount` (ticket 27) -- the two list/count-shaped
queue widgets.

`FilteredList` asks its scope for every Item matching `status`+`window`,
sorted, and reads the "drained queue is a win" rule
(`api.empty_state`'s per-widget judgment call) as: querying `status=Open`
(the outstanding-work reading) with zero results is `empty-and-complete`
**iff** something has ever lived in this scope at all -- a brand-new Area
with nothing tagged to it yet is `empty-and-correct` instead, never a
false "win". Any other status filter returning nothing is always
`empty-and-correct` -- there is no queue to have drained.

`QueueCount` reads `core.items.count_unsorted_items` -- a genuinely
global figure (Unsorted has no Area scope to be filtered by; see
CONTEXT.md/LVTM-0003), so the scope query parameters are accepted for
interface uniformity with the other eight widgets but not used to filter
anything. Zero pending items is always `empty-and-complete` -- the
ticket's own literal example of a win ("e.g. a drained Inbox").
"""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from api_routes.as_of import resolve_as_of
from api_routes.deps import get_conn, get_today
from api_routes.empty_state import (
    EmptyReason,
    broken_view_state,
    empty_state,
    list_envelope,
)
from api_routes.goal_absorption import absorbed_entity_ids
from api_routes.scope import BrokenViewError, ScopeError, ScopeParams, resolve_scope
from core.items import Status, count_unsorted_items
from core.views import Scope

router = APIRouter(prefix="/widgets", tags=["widgets"])

_VALID_STATUSES = {s.value for s in Status} | {"all"}
_VALID_WINDOWS = {"today", "dateless", "all"}
_VALID_SORTS = {"urgency", "created"}


def _items_matching_scope(
    conn: sqlite3.Connection, scope: Scope, status: str, window: str, today: date
) -> list[sqlite3.Row]:
    conditions: list[str] = []
    params: list[object] = []

    if not scope.all_areas:
        placeholders = ",".join("?" for _ in scope.area_ids)
        conditions.append(f"area_id IN ({placeholders})")
        params.extend(scope.area_ids)

    if status != "all":
        conditions.append("status = ?")
        params.append(status)

    if window == "today":
        conditions.append("due_date = ?")
        params.append(today.isoformat())
    elif window == "dateless":
        conditions.append("due_date IS NULL")

    where = " AND ".join(conditions) if conditions else "1 = 1"
    return conn.execute(f"SELECT * FROM item_live WHERE {where}", params).fetchall()


def _sort_items(rows: list[sqlite3.Row], sort: str) -> list[sqlite3.Row]:
    if sort == "created":
        return sorted(rows, key=lambda r: (r["created_at"], r["id"]))
    # "urgency": dateless last (no due date to be urgent about), else
    # soonest due_date first, then oldest-created first as a tiebreak.
    return sorted(
        rows,
        key=lambda r: (r["due_date"] is None, r["due_date"] or "", r["created_at"], r["id"]),
    )


def _serialize_item(row: sqlite3.Row) -> dict[str, object]:
    return {
        "id": row["id"],
        "kind": row["kind"],
        "body": row["body"],
        "area_id": row["area_id"],
        "status": row["status"],
        "due_date": row["due_date"],
        "created_at": row["created_at"],
    }


@router.get("/filtered-list")
def filtered_list(
    area_id: list[int] | None = Query(default=None),
    all_areas: bool = Query(default=False),
    view_id: int | None = Query(default=None),
    status: str = Query(default="Open"),
    window: str = Query(default="all"),
    sort: str = Query(default="urgency"),
    as_of: str | None = Query(default=None),
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    # ⚠️ Ticket 104 — `viewing` is the day reported on; `today` is
    # how far history has run. `_items_matching_scope` uses it to
    # decide overdue/due-today, so a historical read must pass the
    # viewed day or every Task would be judged against now.
    viewing = resolve_as_of(as_of, today)
    try:
        scope = resolve_scope(conn, ScopeParams(area_id=area_id, all_areas=all_areas, view_id=view_id))
    except BrokenViewError as exc:
        return list_envelope([], broken_view_state(str(exc)))
    except ScopeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if status not in _VALID_STATUSES:
        raise HTTPException(status_code=400, detail=f"unknown status {status!r}")
    if window not in _VALID_WINDOWS:
        raise HTTPException(status_code=400, detail=f"unknown window {window!r}")
    if sort not in _VALID_SORTS:
        raise HTTPException(status_code=400, detail=f"unknown sort {sort!r}")

    # Goal absorption (LVTM-0019, per-surface): a Task linked to a Goal
    # tagged with one of this scope's Areas renders inside that Goal's
    # block instead, never also here.
    absorbed = absorbed_entity_ids(conn, scope)

    rows = [r for r in _items_matching_scope(conn, scope, status, window, viewing)
            if r["id"] not in absorbed.task_ids]
    rows = _sort_items(rows, sort)
    items = [_serialize_item(r) for r in rows]

    if items:
        return list_envelope(items, None)

    if status == Status.OPEN.value:
        any_ever = any(
            r["id"] not in absorbed.task_ids
            for r in _items_matching_scope(conn, scope, "all", "all", viewing)
        )
        if any_ever:
            reason = empty_state(
                EmptyReason.EMPTY_AND_COMPLETE,
                "Nothing outstanding — the queue is drained.",
            )
        else:
            reason = empty_state(EmptyReason.EMPTY_AND_CORRECT, "Nothing here yet.")
    else:
        reason = empty_state(EmptyReason.EMPTY_AND_CORRECT, "Nothing matches this filter.")

    return list_envelope([], reason)


@router.get("/queue-count")
def queue_count(
    area_id: list[int] | None = Query(default=None),
    all_areas: bool = Query(default=False),
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, object]:
    # `area_id`/`all_areas` are accepted-but-unused: `count_unsorted_items`
    # is a genuinely global figure (Unsorted has no Area scope), kept in
    # this signature only so every one of the nine widget endpoints shares
    # the same calling convention.
    del area_id, all_areas
    count = count_unsorted_items(conn)
    if count == 0:
        return {
            "count": 0,
            "empty": empty_state(
                EmptyReason.EMPTY_AND_COMPLETE,
                "Inbox is drained — nothing waiting to be triaged.",
            ),
        }
    return {"count": count, "empty": None}
