"""One inbound message, start to finish: classify, then execute, holding
an `Unclassified` row on total classification failure (04 D8;
CONTEXT.md "Unclassified"). `classify_and_execute` is the one function
both `bot.py` (a fresh message) and `bot_ops.unclassified_ops.
retry_unclassified` (re-running the classifier against a previously-held
message's `raw_text`) call -- written once so the two paths can never
drift on what "classify, then execute" means.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date

from bot_ops.classifier import ModelCaller, classify_message
from bot_ops.execute import execute_operations
from bot_ops.receipts import ExecutionResult
from core.unclassified import hold_unclassified


def classify_and_execute(
    conn: sqlite3.Connection, text: str, today: date, call_model: ModelCaller
) -> ExecutionResult | None:
    """Classify `text` and execute whatever comes back. Returns `None`
    (never an empty `ExecutionResult`) when classification itself failed
    twice -- the caller decides what "failed" means for its own state
    (hold a fresh row, or leave an existing one live)."""
    classification = classify_message(conn, text, today, call_model)
    if classification is None:
        return None
    return execute_operations(conn, classification.operations, today)


@dataclass(frozen=True)
class DispatchOutcome:
    """Exactly one of the two fields is populated. `result` means the
    message classified (possibly into zero Operations) and was executed;
    `unclassified_id` means classification failed twice and the raw text
    is now held."""

    result: ExecutionResult | None
    unclassified_id: int | None


def handle_inbound_text(
    conn: sqlite3.Connection, text: str, today: date, call_model: ModelCaller
) -> DispatchOutcome:
    """The fresh-message entrypoint: classify, execute, or hold a new
    `Unclassified` row -- never dropped, never filed as a Note."""
    result = classify_and_execute(conn, text, today, call_model)
    if result is None:
        unclassified_id = hold_unclassified(
            conn, text, failure_reason="model unreachable or returned unparseable output twice"
        )
        return DispatchOutcome(result=None, unclassified_id=unclassified_id)
    return DispatchOutcome(result=result, unclassified_id=None)
