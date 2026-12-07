"""The declined half of the confirmation gate (04 D10, LVTM-0029).

Writes nothing, and takes the operation only so a caller has something to
log -- there is no DB access here to decline. Split out of
`bot_ops/execute.py` to keep that file under the 300-line convention.
"""
from __future__ import annotations

from bot_ops.close_goal import CloseGoalOperation
from bot_ops.operations import (
    ActionOperation,
    CompletionOperation,
    CreateOperation,
    EntryOperation,
    FoodLookupProposal,
    FoodOperation,
    ItemOperation,
    ReadingOperation,
)


def decline_operation(
    operation: ActionOperation
    | CreateOperation
    | EntryOperation
    | CompletionOperation
    | ReadingOperation
    | ItemOperation
    | FoodOperation
    | FoodLookupProposal
    | CloseGoalOperation,
) -> str:
    """Writes nothing at all -- the declined half of 04 D10's split and
    33 D1's confirmation gate. Takes the operation only so a caller has
    something to log; there is no DB access here to decline.

    ⚠️ A declined creation must leave nothing behind, which is free here
    only because `execute_operations` never wrote it in the first place
    (LVTM-0029 rule 1) -- there is no half-created row to clean up.

    A declined voice write leaves no row (33's validation gate) since
    voice operations are never written until confirmation (33 D1)."""
    if isinstance(operation, CloseGoalOperation):
        return "👍 Nothing closed — nothing was written."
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
    elif isinstance(operation, FoodOperation):
        return f'Cancelled: log "{operation.food_name}".'
    elif isinstance(operation, FoodLookupProposal):
        # ⚠️ D4's other half of "write nothing and store nothing": nothing
        # was written to reach this state (the lookup itself never writes),
        # so there is nothing here to clean up either -- the same shape as
        # CreateOperation's own note above.
        return f'Cancelled: log "{operation.food_name}" (not saved to your food table).'
    else:  # pragma: no cover - defensive
        return "Cancelled."
