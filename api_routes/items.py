"""Completing and deleting an Item — the Item state changes the web UI may make.

⚠️ `api_routes/edit.py` refuses `PATCH item.status` outright, and says
why: *"status is special — complete a task with `core.items.complete_task`
or delete it with `core.items.delete_item`. This is an event record, not
a setting."* That refusal was correct and has always been correct. What
was missing is the route it points at, so `Today` could list a Task due
today and offer no way to finish it — the user tapped a row expecting it
to close and nothing happened.

A completion is an **event**, which is why it is a POST to its own path
rather than a field on an edit: `completed_on` is stamped, the heatmap
Mark and the XP fold both read it, and a dateless Task earns neither
(LVTM-0013/LVTM-0022). None of that is expressible as "set a column".

⚠️ **`DELETE` closed the other half of that same refusal (ticket 75).**
The refusal above names *two* functions and only `complete_task` had a
route, so an Idea or a Note on `Today` was a genuine dead end: it renders
in the `Anytime` list by design (`OpenLoopsSection`: *"an Idea or a Note
lives here too and never reaches Done — it is promoted or deleted"*),
correctly gets no completion control, and then had neither of the two
actions it is supposed to have instead. Exactly the shape of the gap
ticket 50 fixed for completion — the affordance was missing by omission,
not by design.

`DELETE` rather than a `POST .../delete`, following the one existing
precedent for a soft-delete in this API (`DELETE /views/{id}`, 204). The
soft-ness is invisible here on purpose: LVTM-0002 means the row survives
with `deleted_at` set, which is a storage fact, not a different verb.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, HTTPException

from api_routes.deps import get_conn, get_today
from core.items import complete_task, delete_item, get_item

router = APIRouter(prefix="/items", tags=["items"])


@router.post("/{item_id}/complete")
def complete_item_route(
    item_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    """Move a Task `Open -> Done`, stamping today as `completed_on`.

    ⚠️ Refuses an Idea or a Note. `core.items.complete_task` enforces
    that itself — Ideas and Notes never reach `Done`, they are promoted
    or deleted — and this route lets that refusal through as a 400 rather
    than second-guessing it. Deliberately not caught and softened: a Note
    silently "completing" would put a status on a row nothing reads it
    from.
    """
    if get_item(conn, item_id) is None:
        raise HTTPException(status_code=404, detail=f"item {item_id} does not exist")
    try:
        complete_task(conn, item_id, completed_on=today)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}


@router.delete("/{item_id}", status_code=204)
def delete_item_route(
    item_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
) -> None:
    """Soft-delete any Item, of any kind or status (LVTM-0002 — the row
    stays, flipped to `Deleted` with a `deleted_at` stamp).

    ⚠️ **Accepts every kind, deliberately.** `complete_task` above refuses
    an Idea or a Note because they have no `Done` to reach; delete is the
    affordance that *replaces* completion for them, so refusing a kind
    here would re-create the dead end this route exists to close. A Task
    is deletable too: "captured by mistake" is not "finished", and
    completing one to clear it would book a Mark and XP for work never
    done (LVTM-0022).

    ⚠️ **404 and 400 are distinguished, and the 400 matters.**
    `core.items.delete_item` raises for a missing row *and* for an
    already-Deleted one; collapsing both to 404 would report "never
    existed" for a row that plainly does. The already-deleted case is
    reachable in normal use — two taps on a slow Tailscale link, or a row
    the bot deleted while the page held a stale list — and `delete_item`
    refuses it rather than silently no-op'ing, so a double-delete cannot
    hide a bug. That refusal surfaces as 400 with its own reason.
    """
    if get_item(conn, item_id) is None:
        raise HTTPException(status_code=404, detail=f"item {item_id} does not exist")
    try:
        delete_item(conn, item_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
