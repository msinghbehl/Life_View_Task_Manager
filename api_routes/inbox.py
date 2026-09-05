"""`GET /unclassified` and `POST /unclassified/{id}/retry` -- the Inbox
queue (`web/src/lib/gapApi.ts::unclassifiedApi`).

⚠️ **Design decision: Retry is NOT wired to the classifier from this
process.** `bot_ops.unclassified_ops.retry_unclassified` needs a
`ModelCaller` -- a live OpenRouter call, built by
`telegram_client.make_model_caller` -- and today **this API process
makes zero model calls**; `bot.py`'s long-poll loop is the only thing
that ever classifies a message. Three separate reasons converged on
this, not just "it wasn't wired up yet":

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

from api_routes.deps import get_conn
from core.unclassified import get_unclassified_or_raise, list_live_unclassified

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
