"""`POST /habits/{id}/completions` -- the Habit Completion **Backfill**
(LVTM-0025: "the past was incomplete"), closing `web/src/lib/gapApi.ts`'s
`backfillApi.habitCompletion` gap.

Split into its own file rather than folded into `api_routes/versions.py`
purely to keep each file under this project's ~300-line convention --
this route has nothing to do with a Version's Supersede/Correct pair, it
shares only the `/habits` URL prefix.

⚠️ **A Backfill must never lower a stored high-water mark**
(LVTM-0025/LVTM-0027). This route adds no such logic of its own --
`core.habit_log.log_completion` already guarantees it: every call routes
through `_advance_best_streak`, which stores `max(stored, fold)` and can
only hold or raise `best_streak`, never lower it. (Contrast
`core.habit_log.void_completion` / a schedule Correction, which route
through `_apply_correction_best_streak` instead and *may* lower it --
this route never calls either of those.) `log_completion` also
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
from core.habit_log import log_completion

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
        completion_id = log_completion(conn, habit_id, occurred_on, today)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {"id": completion_id}
