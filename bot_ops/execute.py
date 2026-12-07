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

from bot_ops.classifier import ModelCaller
from bot_ops.close_goal import CloseGoalOperation, confirm_close_goal
from bot_ops.execute_actions import build_pending_confirmation, confirm_action
from bot_ops.execute_creates import build_create_confirmation, confirm_create
# Re-exported so `bot_ops.execute` stays the one import site for the
# confirm/decline pair. Splitting the file was a size change, not an
# API change, and callers should not have to know where it moved.
from bot_ops.execute_decline import decline_operation as decline_operation
from bot_ops.execute_food import confirm_food_lookup, confirm_known_food, execute_food_operation
from bot_ops.execute_freeze import build_freeze_confirmation, confirm_freeze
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
from bot_ops.humanize_refusal import humanize_refusal
from bot_ops.level_receipt import level_change_line
from bot_ops.open_tasks import task_choice_question
from bot_ops.operations import (
    ActionOperation, CompletionOperation, CreateOperation, EntryOperation, FoodLookupProposal,
    FoodOperation, FreezeOperation, ItemOperation, Operation, ReadingOperation, TaskChoiceOperation,
)
from bot_ops.food_entry_guard import partition_echoed_entries
from bot_ops.receipts import ExecutionResult, PendingConfirmation, Question, Receipt
from core.economy.level import level


def execute_operations(
    conn: sqlite3.Connection,
    operations: Sequence[Operation],
    today: date,
    from_voice: bool = False,
    transcript: str | None = None,
    call_model: ModelCaller | None = None,
    *,
    food_model: ModelCaller | None = None,
) -> ExecutionResult:
    """Walk one message's Operation list, writing every new-row
    Operation immediately (unless from_voice=True) and collecting every
    id-naming Operation as a `PendingConfirmation` instead. Returns all
    three outcome kinds together so a caller (`bot.py`, or a test) never
    has to guess which list an outcome landed in.

    When from_voice=True (33 D1), every new-row Operation is gated behind
    a confirmation prompt instead of being written immediately. The prompt
    includes the verbatim transcript and the resolved entity (33 D2 & D3).
    `transcript` is required and non-empty when from_voice=True.

    `call_model` (ticket 34) is used ONLY for a `FoodOperation` naming a
    food not already in the food table -- the one OpenRouter lookup D5
    allows. Every other Operation kind ignores it; it may be left `None`
    for any test or caller that never emits a `FoodOperation`."""
    result = ExecutionResult.empty()
    level_before = level(conn, today)

    # ⚠️ Ticket 97. Run BEFORE anything is written, because the defect it
    # removes is a *duplicate* of a write this same batch is about to
    # make -- dropping it afterwards would mean voiding an Entry that had
    # already moved a gauge and fired a receipt.
    operations, echo_questions = partition_echoed_entries(conn, list(operations))
    result.questions.extend(echo_questions)

    for op in operations:
        # ⚠️ A refusal from `core/` must reach the user as words, never as
        # an exception. `bot.py`'s poller wraps `dispatch_update` in
        # `except Exception`, logs, and advances the offset -- so a raise
        # here is delivered as *complete silence*, and the user cannot
        # tell it apart from a successful capture. Found by simulation:
        # "$40 on dinner out" resolved against a COUNT Allowance and
        # raised `Entry unit USD does not match allowance 5's unit COUNT`,
        # which the person would have experienced as the bot ignoring them.
        # Only `ValueError` is caught -- that is `core`'s refusal channel,
        # and its messages are written to be read. Anything else is a real
        # defect and must keep crashing loudly.
        try:
            _execute_one(
                result, conn, op, today, from_voice, transcript, call_model, food_model=food_model
            )
        except ValueError as exc:
            humanized = humanize_refusal(conn, str(exc))
            result.questions.append(Question(f"⚠️ {humanized}", op))

    _maybe_append_level_up(result, conn, today, level_before)
    return result


def _execute_one(  # noqa: PLR0913 -- mirrors execute_operations' own signature
    result: ExecutionResult,
    conn: sqlite3.Connection,
    op: Operation,
    today: date,
    from_voice: bool,
    transcript: str | None,
    call_model: ModelCaller | None,
    *,
    food_model: ModelCaller | None = None,
) -> None:
    """Route one Operation to its executor. Split out of the loop above so
    a `core` refusal can be caught per-operation: one bad Operation in a
    three-Operation message must not discard the other two."""
    if isinstance(op, ItemOperation):
        if from_voice:
            result.pending.append(build_voice_item_confirmation(conn, op, transcript or "", proposed_date=today))
        else:
            result.receipts.append(_execute_item(conn, op, today))
    elif isinstance(op, EntryOperation):
        if from_voice:
            confirmation = build_voice_entry_confirmation(conn, op, transcript or "", proposed_date=today)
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
            confirmation = build_voice_completion_confirmation(conn, op, transcript or "", proposed_date=today)
            if confirmation is None:
                # Completion with no resolved habit still asks the Question
                _dispatch(result, _execute_completion(conn, op, today))
            else:
                result.pending.append(confirmation)
        else:
            _dispatch(result, _execute_completion(conn, op, today))
    elif isinstance(op, ReadingOperation):
        if from_voice:
            confirmation = build_voice_reading_confirmation(conn, op, transcript or "", proposed_date=today)
            if confirmation is None:
                # Reading with ambiguous Goal target still asks the Question
                # (ticket 36: same guard as _execute_reading)
                _dispatch(result, _execute_reading(conn, op, today))
            else:
                result.pending.append(confirmation)
        else:
            _dispatch(result, _execute_reading(conn, op, today))
    elif isinstance(op, FoodOperation):
        outcome = execute_food_operation(
            conn, op, today, from_voice, call_model, transcript or "", food_model=food_model
        )
        if isinstance(outcome, PendingConfirmation):
            result.pending.append(outcome)
        elif isinstance(outcome, Question):
            # ⚠️ A failed nutrition lookup must reach the user as a
            # question, never as an exception: `bot.py`'s poller
            # isolates a raising update and advances the offset, so a
            # raise here would land as total silence -- which, on a
            # path used at mealtimes several times a day, is
            # indistinguishable from success.
            result.questions.append(outcome)
        else:
            result.receipts.append(outcome)
    elif isinstance(op, CreateOperation):
        # ⚠️ Never executed inline -- a creation is always proposed and
        # never written on the model's say-so (LVTM-0029 rule 1).
        result.pending.append(build_create_confirmation(conn, op, proposed_date=today))
    elif isinstance(op, ActionOperation):
        result.pending.append(build_pending_confirmation(conn, op, proposed_date=today))
    elif isinstance(op, FreezeOperation):
        # ⚠️ Proposed, never inline -- `pause` on ONE entity already waits
        # for a tap (04 D10), and this pauses every Habit and Allowance for
        # a day. A refusal comes back as a Question, not an exception: a
        # raise reaches the user as silence, and silence after "freeze
        # today" reads exactly like success.
        _dispatch_pending(result, build_freeze_confirmation(conn, op, today=today))
    elif isinstance(op, TaskChoiceOperation):
        # Ticket 74 D3: two or more open Tasks fit a "done", so it asks.
        result.questions.append(task_choice_question(conn, op))
    else:  # pragma: no cover - defensive, the Union above is exhaustive
        raise TypeError(f"unknown operation type {type(op).__name__}")


def _dispatch_pending(
    result: ExecutionResult, outcome: PendingConfirmation | Question
) -> None:
    """A proposal that turned out to be impossible comes back as a
    Question and must be voiced, never queued as something tappable."""
    if isinstance(outcome, Question):
        result.questions.append(outcome)
    else:
        result.pending.append(outcome)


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
    | ItemOperation
    | FreezeOperation
    | CloseGoalOperation
    | FoodOperation
    | FoodLookupProposal,
    today: date,
) -> Receipt:
    """Perform the write a `PendingConfirmation` was waiting on. Dispatches
    to the appropriate executor based on operation type:
    - `CreateOperation` -> `bot_ops.execute_creates.confirm_create`
    - `ActionOperation` -> `bot_ops.execute_actions.confirm_action`
    - `EntryOperation`/`CompletionOperation`/`ReadingOperation`/`ItemOperation`
      -> the same `_execute_*` functions that would run inline for typed
      capture (33), ensuring there is exactly one implementation of each write
    - `FoodOperation`/`FoodLookupProposal` (34) -> `bot_ops.execute_food`'s
      `confirm_known_food`/`confirm_food_lookup` -- a known food arriving by
      voice, or an unknown food of either origin (D4)

    Wraps all executors with the same level-up check `execute_operations`
    runs, so a confirmed operation's own receipt can carry a level-up line."""
    level_before = level(conn, today)
    if isinstance(operation, CreateOperation):
        receipt = confirm_create(conn, operation, today)
    elif isinstance(operation, ActionOperation):
        receipt = confirm_action(conn, operation, today)
    elif isinstance(operation, FoodOperation):
        receipt = confirm_known_food(conn, operation, today)
    elif isinstance(operation, FoodLookupProposal):
        receipt = confirm_food_lookup(conn, operation, today)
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
        outcome = _execute_reading(conn, operation, today)
        # Same as Entry and Completion above: reaching a confirmation means
        # the target was already certain (`build_voice_reading_confirmation`
        # returns None otherwise, 36 D4), so a Question here is a real
        # defect -- and without this branch it would be returned as a
        # `Receipt`, which type-checks only by accident because both carry
        # a `.text`.
        if isinstance(outcome, Question):
            raise ValueError(f"confirmed Reading has an ambiguous Goal: {operation}")
        receipt = outcome
    elif isinstance(operation, FreezeOperation):
        receipt = confirm_freeze(conn, operation, today)
    elif isinstance(operation, CloseGoalOperation):
        receipt = confirm_close_goal(conn, operation, today)
    else:  # pragma: no cover - defensive, the Union above is exhaustive
        raise TypeError(f"unknown operation type {type(operation).__name__}")

    line = level_change_line(level_before, level(conn, today))
    if line is not None:
        receipt = Receipt(
            text=f"{receipt.text}\n\n{line}",
            entity_table=receipt.entity_table,
            entity_id=receipt.entity_id,
        )
    return receipt
