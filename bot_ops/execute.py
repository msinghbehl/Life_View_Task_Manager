"""Operations -> writes -- the seam with NO model involved at all (04's
own testing decision; CONTEXT.md "Operation"/"Receipt").

`execute_operations` handles the four new-row Operation kinds, which land
immediately (04 D10): `ItemOperation`, `EntryOperation`,
`CompletionOperation`, `ReadingOperation`. An `ActionOperation` is never
written here -- it always becomes a `PendingConfirmation`; only
`confirm_operation` (delegating to `bot_ops.execute_actions`) performs
the actual write, once a tap has confirmed it.

⚠️ **The Entry rule, enforced structurally, not just by convention.**
`_execute_entry` is the only function in this module that may call
`core.entries.create_entry`, and it only ever does so after checking
`op.allowance_ids` is non-empty -- an ambiguous or unresolved Entry
becomes a `Question` and returns before reaching that call at all.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from datetime import date

from bot_ops.execute_actions import build_pending_confirmation, confirm_action
from bot_ops.execute_creates import build_create_confirmation, confirm_create
from bot_ops.execute_writes import (
    _execute_completion,
    _execute_entry,
    _execute_item,
    _execute_reading,
    _maybe_append_level_up,
)
from bot_ops.execute_voice import (
    build_voice_completion_confirmation,
    build_voice_entry_confirmation,
    build_voice_item_confirmation,
    build_voice_reading_confirmation,
)
from bot_ops.operations import (
    ActionOperation,
    CreateOperation,
    CompletionOperation,
    EntryOperation,
    ItemOperation,
    Operation,
    ReadingOperation,
)
from bot_ops.receipts import ExecutionResult, Question, Receipt
from core.economy_level import level


def execute_operations(
    conn: sqlite3.Connection,
    operations: Sequence[Operation],
    today: date,
    from_voice: bool = False,
    transcript: str | None = None,
) -> ExecutionResult:
    """Walk one message's Operation list, writing every new-row
    Operation immediately (unless from_voice=True) and collecting every
    id-naming Operation as a `PendingConfirmation` instead. Returns all
    three outcome kinds together so a caller (`bot.py`, or a test) never
    has to guess which list an outcome landed in.

    When from_voice=True (33 D1), every new-row Operation is gated behind
    a confirmation prompt instead of being written immediately. The prompt
    includes the verbatim transcript and the resolved entity (33 D2 & D3).
    `transcript` is required and non-empty when from_voice=True."""
    result = ExecutionResult.empty()
    level_before = level(conn, today)

    for op in operations:
        if isinstance(op, ItemOperation):
            if from_voice:
                result.pending.append(build_voice_item_confirmation(conn, op, transcript or ""))
            else:
                result.receipts.append(_execute_item(conn, op, today))
        elif isinstance(op, EntryOperation):
            if from_voice:
                confirmation = build_voice_entry_confirmation(conn, op, transcript or "")
                if confirmation is None:
                    # Entry with no resolved allowances still asks the Question (33 D:
                    # "An EntryOperation with empty allowance_ids must still produce
                    # the existing Question, not a confirmation").
                    _dispatch(result, _execute_entry(conn, op, today))
                else:
                    result.pending.append(confirmation)
            else:
                _dispatch(result, _execute_entry(conn, op, today))
        elif isinstance(op, CompletionOperation):
            if from_voice:
                confirmation = build_voice_completion_confirmation(conn, op, transcript or "")
                if confirmation is None:
                    # Completion with no resolved habit still asks the Question
                    _dispatch(result, _execute_completion(conn, op, today))
                else:
                    result.pending.append(confirmation)
            else:
                _dispatch(result, _execute_completion(conn, op, today))
        elif isinstance(op, ReadingOperation):
            if from_voice:
                result.pending.append(build_voice_reading_confirmation(conn, op, transcript or ""))
            else:
                result.receipts.append(_execute_reading(conn, op, today))
        elif isinstance(op, CreateOperation):
            # ⚠️ Never executed inline -- a creation is always proposed and
            # never written on the model's say-so (LVTM-0029 rule 1).
            result.pending.append(build_create_confirmation(conn, op))
        elif isinstance(op, ActionOperation):
            result.pending.append(build_pending_confirmation(conn, op))
        else:  # pragma: no cover - defensive, the Union above is exhaustive
            raise TypeError(f"unknown operation type {type(op).__name__}")

    _maybe_append_level_up(result, conn, today, level_before)
    return result


def _dispatch(result: ExecutionResult, outcome: Receipt | Question) -> None:
    if isinstance(outcome, Question):
        result.questions.append(outcome)
    else:
        result.receipts.append(outcome)


def confirm_operation(
    conn: sqlite3.Connection,
    operation: ActionOperation
    | CreateOperation
    | EntryOperation
    | CompletionOperation
    | ReadingOperation
    | ItemOperation,
    today: date,
) -> Receipt:
    """Perform the write a `PendingConfirmation` was waiting on. Dispatches
    to the appropriate executor based on operation type:
    - `CreateOperation` -> `bot_ops.execute_creates.confirm_create`
    - `ActionOperation` -> `bot_ops.execute_actions.confirm_action`
    - `EntryOperation`/`CompletionOperation`/`ReadingOperation`/`ItemOperation`
      -> the same `_execute_*` functions that would run inline for typed
      capture (33), ensuring there is exactly one implementation of each write

    Wraps all executors with the same level-up check `execute_operations`
    runs, so a confirmed operation's own receipt can carry a level-up line."""
    level_before = level(conn, today)
    if isinstance(operation, CreateOperation):
        receipt = confirm_create(conn, operation, today)
    elif isinstance(operation, ActionOperation):
        receipt = confirm_action(conn, operation, today)
    elif isinstance(operation, ItemOperation):
        receipt = _execute_item(conn, operation, today)
    elif isinstance(operation, EntryOperation):
        outcome = _execute_entry(conn, operation, today)
        # Entry can return a Question if somehow called with empty allowance_ids,
        # but confirmation should only be reached with resolved allowances. Treat
        # Question as an error rather than a valid outcome.
        if isinstance(outcome, Question):
            raise ValueError(f"confirmed Entry has no resolved allowances: {operation}")
        receipt = outcome
    elif isinstance(operation, CompletionOperation):
        outcome = _execute_completion(conn, operation, today)
        # Same as Entry: a confirmed Completion should always have a habit_id.
        if isinstance(outcome, Question):
            raise ValueError(f"confirmed Completion has no resolved habit: {operation}")
        receipt = outcome
    elif isinstance(operation, ReadingOperation):
        receipt = _execute_reading(conn, operation, today)
    else:  # pragma: no cover - defensive, the Union above is exhaustive
        raise TypeError(f"unknown operation type {type(operation).__name__}")

    level_after = level(conn, today)
    if level_after > level_before:
        receipt = Receipt(
            text=f"{receipt.text}\n\n🎉 Level up! You're now Level {level_after}.",
            entity_table=receipt.entity_table,
            entity_id=receipt.entity_id,
        )
    return receipt


def decline_operation(
    operation: ActionOperation
    | CreateOperation
    | EntryOperation
    | CompletionOperation
    | ReadingOperation
    | ItemOperation,
) -> str:
    """Writes nothing at all -- the declined half of 04 D10's split and
    33 D1's confirmation gate. Takes the operation only so a caller has
    something to log; there is no DB access here to decline.

    ⚠️ A declined creation must leave nothing behind, which is free here
    only because `execute_operations` never wrote it in the first place
    (LVTM-0029 rule 1) -- there is no half-created row to clean up.

    A declined voice write leaves no row (33's validation gate) since
    voice operations are never written until confirmation (33 D1)."""
    if isinstance(operation, CreateOperation):
        return f'Cancelled: create {operation.commitment_kind.value} "{operation.name}".'
    elif isinstance(operation, ActionOperation):
        return f"Cancelled: {operation.verb.value} {operation.ref.table.value} #{operation.ref.id}."
    elif isinstance(operation, ItemOperation):
        return f'Cancelled: capture Item "{operation.body}".'
    elif isinstance(operation, EntryOperation):
        return "Cancelled: log entry."
    elif isinstance(operation, CompletionOperation):
        return f"Cancelled: mark {operation.habit_name} done."
    elif isinstance(operation, ReadingOperation):
        return "Cancelled: log reading."
    else:  # pragma: no cover - defensive
        return "Cancelled."
