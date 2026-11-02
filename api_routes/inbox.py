"""`GET /unclassified` and `POST /unclassified/{id}/retry` -- the Inbox
queue (`web/src/lib/inboxApi.ts::unclassifiedApi`).

⚠️ **Design decision: Retry is NOT wired to the classifier from this
process.** `bot_ops.unclassified_ops.retry_unclassified` needs a
`ModelCaller` -- a live OpenRouter call, built by
`clients.openrouter.make_model_caller`. ⚠️ **Updated by ticket 113**: this
API process is no longer a zero-model-call process -- `api_routes
/deps.py::get_model_caller` now backs the Block Review's `generate`
route, the one deliberate exception, with its own full reasoning in
that dependency's docstring. The claim below is narrower than it once
was: `bot.py`'s long-poll loop remains the only thing that ever
classifies a captured message (the specific job Retry would also be
doing), not the only thing that ever calls a model at all. Three
separate reasons converged on keeping Retry itself unwired, not just
"it wasn't wired up yet":

1. **LVTM-0009 ("the bot records events; the web UI configures")** is
   about *which side of the system a write belongs on*, not merely
   "who owns the code today". A Retry re-attempts the exact same
   capture-classification event the bot itself failed twice on -- that
   is squarely "recording an event", the bot's half of that ADR, not
   "configuring a value", the web UI's half. Wiring it here would put
   the same kind of write on both sides of a boundary this project drew
   on purpose.
2. **"Every rule has exactly one implementation"** (this project's own
   stack section). `bot_ops.dispatch.classify_and_execute` is that one
   implementation of "turn raw text into Operations and run them". A
   second call site here would not duplicate logic today, but it does
   duplicate the *decision* of which process is allowed to call the
   model and spend the OpenRouter budget CLAUDE.md already prices at
   "~$0.25-1/month" for the bot's own usage -- a number that assumed
   exactly one caller.
3. **Practical cost**: a synchronous OpenRouter round-trip inside an
   HTTP request handler is a genuinely different latency/timeout/retry
   shape than a background long-poll loop absorbing it, and it would
   require provisioning `OPENROUTER_API_KEY` into a second process for
   a path this phase was never asked to design a timeout story for.

`POST /unclassified/{id}/retry` therefore returns a plain, honest `501`
-- never a fake `{"ok": true}` -- rather than silently no-opping. The
right home for real retry-from-the-web is most likely a small queue
table `bot.py`'s own loop drains (mirroring
`coaching_note_regen_queue`'s already-shipped pattern in
`migrations/0016_coaching_note_regen_queue.sql`), not a synchronous call
from this route -- flagged here as the concrete next step rather than
guessed at silently.
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api_routes.deps import get_conn
from core.areas import get_unsorted_area
from core.items import Kind, create_item
from core.sources import Source
from core.unclassified import get_unclassified_or_raise, list_live_unclassified, mark_resolved

router = APIRouter(prefix="/unclassified", tags=["unclassified"])


@router.get("")
def list_unclassified_route(conn: sqlite3.Connection = Depends(get_conn)) -> list[dict[str, object]]:
    return [
        {
            "id": row["id"],
            "raw_text": row["raw_text"],
            "captured_at": row["created_at"],
        }
        for row in list_live_unclassified(conn)
    ]


@router.post("/{unclassified_id}/retry")
def retry_unclassified_route(
    unclassified_id: int, conn: sqlite3.Connection = Depends(get_conn)
) -> dict[str, object]:
    try:
        get_unclassified_or_raise(conn, unclassified_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    raise HTTPException(
        status_code=501,
        detail=(
            "retry is not implemented on the API process -- classification "
            "requires an OpenRouter call that only bot.py's long-poll loop "
            "makes today; see this module's docstring for the full reasoning"
        ),
    )


class KeepBody(BaseModel):
    """What to file a held message as. `body` is editable because the
    point of manual triage is that the words as sent were not quite
    right; `area_id` may be `None`, which files it to `Unsorted` exactly
    as an abstaining classifier would."""

    kind: str = "Note"
    body: str
    area_id: int | None = None


@router.post("/{unclassified_id}/keep")
def keep_unclassified_route(
    unclassified_id: int, payload: KeepBody, conn: sqlite3.Connection = Depends(get_conn)
) -> dict[str, object]:
    """File a held message as an Item and resolve it.

    ⚠️ Unlike `/retry`, this needs **no model call** -- the user has
    already decided what the thing is, which is the whole point of manual
    triage. That is why it can live on the API process at all while retry
    cannot (LVTM-0009: the bot records events, the web UI configures; a
    person sorting their own inbox is configuring).

    ⚠️ The original `raw_text` is left untouched. `body` creates the Item
    with corrected wording, but the held row keeps a faithful record of
    what was actually sent -- editing it would rewrite history to make the
    past look like it parsed.
    """
    get_or_404(conn, unclassified_id)
    body = payload.body.strip()
    if not body:
        raise HTTPException(status_code=400, detail="body must not be empty")
    try:
        kind = Kind(payload.kind)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=f"unknown kind {payload.kind!r} -- one of {[k.value for k in Kind]}",
        ) from exc

    # ⚠️ `create_item` refuses `area_id=None` outright -- every Item needs
    # exactly one Area. An unplaced capture falls back to `Unsorted`
    # (LVTM-0003), resolved here exactly as `bot_ops.execute_writes` does
    # for a classifier that abstained, rather than by making the caller
    # know Unsorted's id.
    area_id = payload.area_id if payload.area_id is not None else get_unsorted_area(conn)["id"]
    try:
        item_id = create_item(
            conn, kind, body, area_id, source=Source.WEB, allow_unsorted=True
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    mark_resolved(conn, unclassified_id, via="sorted_manually")
    return {"ok": True, "item_id": item_id}


@router.post("/{unclassified_id}/dismiss")
def dismiss_unclassified_route(
    unclassified_id: int, conn: sqlite3.Connection = Depends(get_conn)
) -> dict[str, object]:
    """Resolve a held message **without writing anything**.

    The right answer for a genuine non-event ("skipped the gym today") or
    a stray message ("Okay."). Nothing is deleted: the row keeps its
    `raw_text` and gains `resolved_via = 'sorted_manually'`, so the record
    of what was sent survives (LVTM-0002 -- nothing is ever hard-deleted
    here either).
    """
    get_or_404(conn, unclassified_id)
    mark_resolved(conn, unclassified_id, via="sorted_manually")
    return {"ok": True}


def get_or_404(conn: sqlite3.Connection, unclassified_id: int) -> None:
    try:
        get_unclassified_or_raise(conn, unclassified_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
