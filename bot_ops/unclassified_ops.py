"""Retry: re-running the classifier against a held `Unclassified` row's
own `raw_text` (04 D8; CONTEXT.md "Unclassified"). Lives here rather
than in `core.unclassified` because it genuinely needs the classifier
(`bot_ops.classifier`) and the execute seam (`bot_ops.execute`) --
`core/` never imports `bot_ops/`, so the one Unclassified function that
needs the model lives on this side of that boundary instead. `core/`
keeps the plain table CRUD only.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date

from bot_ops.classifier import ModelCaller
from bot_ops.dispatch import classify_and_execute
from bot_ops.receipts import ExecutionResult
from core.unclassified import (
    get_unclassified_or_raise,
    mark_resolved,
    update_failure_reason,
)


@dataclass(frozen=True)
class RetryOutcome:
    """`result` populated means the Retry succeeded and the row is now
    resolved; `still_unclassified` true means it failed again and the
    same row stays live, with a refreshed `failure_reason`."""

    result: ExecutionResult | None
    still_unclassified: bool


def retry_unclassified(
    conn: sqlite3.Connection, unclassified_id: int, today: date, call_model: ModelCaller,
    *, food_model: ModelCaller | None = None,
) -> RetryOutcome:
    """Re-run classification against the row's original `raw_text`. On
    success, executes the resulting Operations and marks the row
    resolved (`resolved_via='retried'`). On a second, fresh failure the
    row stays live with an updated `failure_reason`, ready for another
    Retry tap -- it is never dropped, and no *second* Unclassified row is
    ever created for the same text.

    If the original message was voice-originated, honors the confirmation
    gate on retry (33: 'a voice note whose classification fails gets held
    as Unclassified... a later /retry then executes it as if typed: immediate
    write, no ✅. The spec draws no such exception; D1 says every write
    originating from a voice note waits for a ✅.')."""
    row = get_unclassified_or_raise(conn, unclassified_id)
    if row["resolved_at"] is not None:
        raise ValueError(f"unclassified id={unclassified_id} is already resolved")

    # Retrieve voice origin and transcript from the held row
    from_voice = bool(row["from_voice"])
    transcript = row["transcript"]

    result = classify_and_execute(
        conn, row["raw_text"], today, call_model, from_voice=from_voice, transcript=transcript,
        food_model=food_model,
    )

    if result is not None:
        mark_resolved(conn, unclassified_id, via="retried")
        return RetryOutcome(result=result, still_unclassified=False)

    update_failure_reason(conn, unclassified_id, "retry failed again -- model unreachable or unparseable")
    return RetryOutcome(result=None, still_unclassified=True)
