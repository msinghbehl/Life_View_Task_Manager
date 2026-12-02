"""What `bot_ops.execute` hands back for one Operation (04 D7; CONTEXT.md
"Receipt"). Three outcomes, never conflated:

- `Receipt` -- a write happened; `text` always states the resulting
  figure (04 D7's own rule -- logging $12 answers "how much is left" in
  the same breath).
- `Question` -- no write happened, because the Operation was genuinely
  ambiguous (an Entry naming zero confidently-resolved Allowances, or a
  Habit name with no confident match) -- CONTEXT.md "Entry": the bot
  asks rather than guessing, and never writes against nothing.
- `PendingConfirmation` -- no write happened yet, because the Operation
  named an existing row (04 D10) -- `bot.py` renders this as an inline
  keyboard; `bot_ops.execute.confirm_operation`/`decline_operation`
  resolve the tap.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING

from bot_ops.operations import (
    ActionOperation,
    CompletionOperation,
    CreateOperation,
    EntryOperation,
    FoodLookupProposal,
    FoodOperation,
    FreezeOperation,
    ItemOperation,
    ReadingOperation,
    TaskChoiceOperation,
)

if TYPE_CHECKING:
    from bot_ops.close_goal import CloseGoalOperation


@dataclass(frozen=True)
class Receipt:
    """A completed write's reply. `entity_table`/`entity_id` are the row
    just written (or acted on), so a caller (`bot.py`) can log or link
    back to it without re-parsing `text`."""

    text: str
    entity_table: str | None = None
    entity_id: int | None = None
    # `(label, callback_data)` pairs, one button each. Only ever a
    # STATELESS callback (ticket 74's `dup:`): a receipt is sent after the
    # write, so there is nothing in memory for a button to point at.
    buttons: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Question:
    """No write happened; `text` is what to ask the user. `operation` is
    the Operation that could not be resolved, kept so a follow-up reply
    (out of this phase's scope to fully wire) has something to retry
    against."""

    text: str
    # ⚠️ Widened for `FreezeOperation` (ticket 85): a freeze that cannot
    # happen — a past day, an already-frozen one — must come back as a
    # Question rather than an exception, because `bot.py`'s poller turns a
    # raise into complete silence, and silence after "freeze today" reads
    # exactly like success.
    operation: EntryOperation | CompletionOperation | FreezeOperation | TaskChoiceOperation
    # As on `Receipt`: stateless `(label, callback_data)` buttons, so a
    # choice survives a restart (ticket 74's `taskdone:`).
    buttons: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class PendingConfirmation:
    """An operation awaiting a ✅ Run tap (04 D10). `prompt_text` is what
    `bot.py` renders alongside the inline keyboard; the operation itself
    is what `confirm_operation`/`decline_operation` are called with once
    the user taps.

    Carries a `CreateOperation` as well as an `ActionOperation` since
    LVTM-0029 -- a creation is gated by the identical mechanism, and the
    ✅ tap is what stands in for `CreateEntityForm`'s "I understand these
    are permanent" checkbox.

    Since ticket 33, also carries voice-originated `EntryOperation`,
    `CompletionOperation`, `ReadingOperation`, and `ItemOperation` --
    every write from voice waits for confirmation (33 D1).

    Since ticket 34, also carries `FoodOperation` (a KNOWN food arriving
    by voice -- 33's rule is unchanged, D4) and `FoodLookupProposal` (an
    UNKNOWN food, always gated regardless of voice/typed, D4).

    Since ticket 42, carries `proposed_date` (the date when the operation
    was proposed, defaulting to None) -- used when confirming to write
    against the proposed day, not the tap day, so a voice note at 23:58
    confirmed at 00:01 lands on the day it was actually captured (D2)."""

    operation: (
        ActionOperation
        | CreateOperation
        | EntryOperation
        | CompletionOperation
        | ReadingOperation
        | ItemOperation
        | FoodOperation
        | FoodLookupProposal
        | CloseGoalOperation
    )
    prompt_text: str
    proposed_date: date | None = None


@dataclass
class ExecutionResult:
    """Everything one call to `execute_operations` produced, split three
    ways so a caller never has to guess which kind of thing is in a list.
    Mutated in place by `execute_operations` as it walks the input list --
    never re-derived, since the three lists are the whole return value."""

    receipts: list[Receipt]
    questions: list[Question]
    pending: list[PendingConfirmation]

    @classmethod
    def empty(cls) -> ExecutionResult:
        return cls(receipts=[], questions=[], pending=[])
