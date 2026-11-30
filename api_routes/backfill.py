"""`POST`/`DELETE /habits/{id}/completions` -- ticking and un-ticking a
Habit, closing `web/src/lib/habitsApi.ts`'s `backfillApi.habitCompletion`
gap.

⚠️ **The same POST serves two different acts**, and the distinction is
LVTM-0025's, not this route's: completing TODAY is an ordinary event,
while completing a PAST day is a **Backfill** ("the past was
incomplete"). `core.habit_log.log_completion` is correct for both, and
both are one write, so one route is right — but the
naming reflects only the second, which is why this note exists rather
than a second endpoint that would do exactly the same thing.

⚠️ `DELETE` is the opposite act and it is **not** symmetric: it is a
**Correction** ("that never happened"), routed through
`core.habit_log.void_completion`. Since LVTM-0040 the two acts no longer
differ in what they do to a record -- the Best is a fold of the log, so
either can raise or lower it as the log says -- but they stay two named
acts. Un-ticking a box you ticked by mistake takes the streak back, so
the Best is never a record of mis-taps (ticket 90).

Split into its own file rather than folded into `api_routes/versions.py`
purely to keep each file under this project's ~300-line convention --
this route has nothing to do with a Version's Supersede/Correct pair, it
shares only the `/habits` URL prefix.

⚠️ **No stored peak to protect** (LVTM-0040, superseding LVTM-0027): the
Best is a fold, so this route adds no peak logic of its own.
`log_completion` also
independently rejects a future `completed_on` and a duplicate live
Completion on the same date; both surface here as a plain 400 rather than
being re-checked.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api_routes.deps import get_conn, get_today
from core.habit_log import log_completion, void_completion
from core.sources import Source

router = APIRouter(prefix="/habits", tags=["habits"])


class BackfillCompletionRequest(BaseModel):
    occurred_on: str
    note: str | None = None


@router.post("/{habit_id}/completions", status_code=201)
def habit_backfill_completion_route(
    habit_id: int,
    body: BackfillCompletionRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    # `note` has nowhere to live -- `habit_completion` carries no note
    # column (unlike `entry`) -- so it is accepted (matching
    # `BackfillPayload`'s optional field) but intentionally dropped
    # rather than guessed into a column that doesn't exist.
    try:
        occurred_on = date.fromisoformat(body.occurred_on)
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail=f"{body.occurred_on!r} is not a valid ISO date"
        ) from exc

    try:
        completion_id = log_completion(
            conn, habit_id, occurred_on, today, source=Source.WEB
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {"id": completion_id}


@router.delete("/{habit_id}/completions/{occurred_on}", status_code=204)
def habit_void_completion_route(
    habit_id: int,
    occurred_on: str,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> None:
    """Un-tick a Habit for one day -- a **Correction**, see the module
    docstring for why this is a Correction rather than a Backfill.

    ⚠️ The date is in the PATH, not a body. A completion is identified by
    `(habit, day)` -- there is no completion id anywhere in the UI, and
    inventing a body for a delete would make the one-tap un-tick a
    two-step form.
    """
    try:
        parsed = date.fromisoformat(occurred_on)
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail=f"{occurred_on!r} is not a valid ISO date"
        ) from exc

    try:
        void_completion(conn, habit_id, parsed, today)
    except ValueError as exc:
        # ⚠️ Includes "there is no live completion on that day", which is
        # reachable by a double-tap on a slow link. Surfaced with `core`'s
        # own message rather than silently succeeding -- answering 204 to
        # a call that changed nothing is the false success CLAUDE.md rules
        # out.
        raise HTTPException(status_code=400, detail=str(exc)) from exc
