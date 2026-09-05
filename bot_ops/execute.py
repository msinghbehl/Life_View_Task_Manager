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
from fractions import Fraction

from bot_ops.execute_actions import build_pending_confirmation, confirm_action
from bot_ops.execute_creates import build_create_confirmation, confirm_create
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
from core.allowance_log import remaining
from core.allowances import get_allowance_or_raise
from core.areas import get_area, get_unsorted_area
from core.economy_level import level
from core.entries import create_entry
from core.goal_readings import current_value, progress
from core.goals import get_goal_or_raise
from core.habit_log import current_streak, log_completion
from core.habits import get_habit_or_raise
from core.items import Kind, create_item_from_classifier
from core.units import Unit


def execute_operations(
    conn: sqlite3.Connection, operations: Sequence[Operation], today: date
) -> ExecutionResult:
    """Walk one message's Operation list, writing every new-row
    Operation immediately and collecting every id-naming Operation as a
    `PendingConfirmation` instead. Returns all three outcome kinds
    together so a caller (`bot.py`, or a test) never has to guess which
    list an outcome landed in."""
    result = ExecutionResult.empty()
    level_before = level(conn, today)

    for op in operations:
        if isinstance(op, ItemOperation):
            result.receipts.append(_execute_item(conn, op, today))
        elif isinstance(op, EntryOperation):
            _dispatch(result, _execute_entry(conn, op, today))
        elif isinstance(op, CompletionOperation):
            _dispatch(result, _execute_completion(conn, op, today))
        elif isinstance(op, ReadingOperation):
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
    conn: sqlite3.Connection, operation: ActionOperation | CreateOperation, today: date
) -> Receipt:
    """Perform the write a `PendingConfirmation` was waiting on. Delegates
    a verb to `bot_ops.execute_actions.confirm_action` and a creation to
    `bot_ops.execute_creates.confirm_create` (LVTM-0029) -- this function
    only wraps them with the same level-up check `execute_operations`
    runs, so a confirmed operation's own receipt can carry a level-up
    line too."""
    level_before = level(conn, today)
    if isinstance(operation, CreateOperation):
        receipt = confirm_create(conn, operation, today)
    else:
        receipt = confirm_action(conn, operation, today)
    level_after = level(conn, today)
    if level_after > level_before:
        receipt = Receipt(
            text=f"{receipt.text}\n\n🎉 Level up! You're now Level {level_after}.",
            entity_table=receipt.entity_table,
            entity_id=receipt.entity_id,
        )
    return receipt


def decline_operation(operation: ActionOperation | CreateOperation) -> str:
    """Writes nothing at all -- the declined half of 04 D10's split.
    Takes the operation only so a caller has something to log; there is
    no DB access here to decline.

    ⚠️ A declined creation must leave nothing behind, which is free here
    only because `execute_operations` never wrote it in the first place
    (LVTM-0029 rule 1) -- there is no half-created row to clean up."""
    if isinstance(operation, CreateOperation):
        return f'Cancelled: create {operation.commitment_kind.value} "{operation.name}".'
    return f"Cancelled: {operation.verb.value} {operation.ref.table.value} #{operation.ref.id}."


# ---------------------------------------------------------------------------
# New-row Operations
# ---------------------------------------------------------------------------


def _execute_item(conn: sqlite3.Connection, op: ItemOperation, today: date) -> Receipt:
    if op.area_id is None:
        area_id = get_unsorted_area(conn)["id"]
        area_label = "Unsorted"
    else:
        area_id = op.area_id
        area_row = get_area(conn, area_id)
        if area_row is None:
            raise ValueError(f"Item op names area_id={area_id}, which does not exist")
        area_label = area_row["label"]

    item_id = create_item_from_classifier(conn, Kind(op.item_kind), op.body, area_id, op.due_date)

    text = f'📥 Captured #{item_id}: "{op.body}" → {area_label}'
    if op.due_date:
        text += f" (due {op.due_date})"
    return Receipt(text, "item", item_id)


def _execute_entry(conn: sqlite3.Connection, op: EntryOperation, today: date) -> Receipt | Question:
    if not op.allowance_ids:
        candidates = ", ".join(op.candidate_names) if op.candidate_names else "any Allowance"
        amount_text = Unit(op.unit).format(op.amount)
        text = (
            f"❓ {amount_text} {op.unit} on {op.occurred_on} — which Allowance does this "
            f"count against? Candidates: {candidates}"
        )
        return Question(text, op)

    # `create_entry` itself calls `core.repair_hooks.on_backfill`
    # (`advance_xp_high_water` + a coaching-note regeneration queue,
    # ticket 26/30 wiring) -- no separate call needed here.
    entry_id = create_entry(
        conn, op.amount, Unit(op.unit), date.fromisoformat(op.occurred_on),
        op.allowance_ids, today, note=op.note,
    )

    names = []
    lines = []
    for allowance_id in op.allowance_ids:
        allowance = get_allowance_or_raise(conn, allowance_id)
        names.append(allowance["name"])
        rem = remaining(conn, allowance_id, today)
        lines.append(f"{allowance['name']}  {Unit(allowance['unit']).format(rem)} left")

    header = f"✅ Entry #{entry_id} {Unit(op.unit).format(op.amount)} {op.unit} → {', '.join(names)}"
    text = header + "\n" + "\n".join(lines)
    return Receipt(text, "entry", entry_id)


def _execute_completion(conn: sqlite3.Connection, op: CompletionOperation, today: date) -> Receipt | Question:
    if op.habit_id is None:
        text = f'❓ Which habit is "{op.habit_name}"? I could not match it confidently.'
        return Question(text, op)

    completed_on = date.fromisoformat(op.completed_on)
    # `log_completion` itself calls `core.repair_hooks.on_backfill` -- no
    # separate call needed here (see `_execute_entry`'s identical note).
    completion_id = log_completion(conn, op.habit_id, completed_on, today)

    habit = get_habit_or_raise(conn, op.habit_id)
    streak = current_streak(conn, op.habit_id, today)
    text = f"✅ {habit['name']} done — streak {streak}"
    return Receipt(text, "habit_completion", completion_id)


def _execute_reading(conn: sqlite3.Connection, op: ReadingOperation, today: date) -> Receipt:
    from core.goal_readings import add_reading

    reading_id = add_reading(conn, op.goal_id, op.amount, date.fromisoformat(op.occurred_on), today, note=op.note)

    goal = get_goal_or_raise(conn, op.goal_id)
    unit = Unit(goal["unit"])
    current = current_value(conn, op.goal_id)
    pct = _percent(progress(conn, op.goal_id))
    text = f"📈 {goal['name']}: {unit.format(current)} {unit.value} ({pct}% to target)"
    return Receipt(text, "goal_reading", reading_id)


def _percent(fraction: Fraction) -> int:
    """Exact integer percentage, floored -- never a float (LVTM-0007's
    rule extended to every derived quantity a receipt displays)."""
    scaled = fraction * 100
    return scaled.numerator // scaled.denominator


def _maybe_append_level_up(
    result: ExecutionResult, conn: sqlite3.Connection, today: date, level_before: int
) -> None:
    level_after = level(conn, today)
    if level_after > level_before:
        result.receipts.append(Receipt(f"🎉 Level up! You're now Level {level_after}."))
