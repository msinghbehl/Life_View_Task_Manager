"""Voice-originated operation confirmation prompts (ticket 33). Every write
from voice waits for a ✅ confirmation, with the prompt showing both the
verbatim transcript and what will be written (33 D2 & D3).

Split from `bot_ops.execute` to keep file sizes under ~300 lines, and to
mirror the pattern of `execute_creates.py` and `execute_actions.py` -- each
module is responsible for building its own confirmation prompts.

The actual write is performed by `bot_ops.execute.confirm_operation`
delegating to the same `_execute_*` functions that would have run inline
for typed capture -- there is exactly one implementation of each write
(CLAUDE.md convention).
"""
from __future__ import annotations

import sqlite3
from datetime import date

from bot_ops.operations import (
    CompletionOperation,
    EntryOperation,
    ItemOperation,
    ReadingOperation,
)
from bot_ops.reading_guard import reading_target_is_certain
from bot_ops.receipts import PendingConfirmation
from core.allowances import get_allowance_or_raise
from core.areas import get_area, get_unsorted_area
from core.goals import get_goal_or_raise
from core.habits import get_habit_or_raise
from core.units import Unit


def _area_label(conn: sqlite3.Connection, area_id: int | None) -> str:
    """Get the area's label, or 'Unsorted' if area_id is None or invalid."""
    if area_id is None:
        area = get_unsorted_area(conn)
        return area["label"] if area else "Unsorted"
    area = get_area(conn, area_id)
    return area["label"] if area is not None else f"Area #{area_id}"


def build_voice_entry_confirmation(
    conn: sqlite3.Connection, op: EntryOperation, transcript: str, proposed_date: date | None = None
) -> PendingConfirmation | None:
    """Build a confirmation prompt for a voice Entry. Returns `None` if the
    operation has no resolved allowances -- in that case, the existing
    `Question` is returned instead (33 D: "An EntryOperation with empty
    allowance_ids must still produce the existing Question, not a
    confirmation").

    The prompt shows the transcript and the resolved allowances with Areas
    (33 D2 & D3).

    `proposed_date` (ticket 42) carries the date when the operation was
    proposed, used when confirming to write against the proposed day
    rather than the tap day."""
    if not op.allowance_ids:
        return None

    allowance_info = []
    for allowance_id in op.allowance_ids:
        allowance = get_allowance_or_raise(conn, allowance_id)
        area_id = allowance["area_id"]
        area = get_area(conn, area_id)
        area_label = area["label"] if area else f"Area #{area_id}"
        allowance_info.append(f"{allowance['name']} ({area_label})")

    amount_text = Unit(op.unit).format(op.amount)
    allowance_text = ", ".join(allowance_info)
    prompt = (
        f"🎤 \"{transcript}\"\n\n"
        f"Log {amount_text} {op.unit} on {op.occurred_on} against {allowance_text}?"
    )
    return PendingConfirmation(op, prompt, proposed_date=proposed_date)


def build_voice_completion_confirmation(
    conn: sqlite3.Connection, op: CompletionOperation, transcript: str, proposed_date: date | None = None
) -> PendingConfirmation | None:
    """Build a confirmation prompt for a voice Completion. Returns `None` if
    the operation has no resolved habit (habit_id is None) -- in that case,
    the existing `Question` is returned instead.

    The prompt shows the transcript and the resolved habit name and Area
    (33 D2 & D3).

    `proposed_date` (ticket 42) carries the date when the operation was
    proposed, used when confirming to write against the proposed day
    rather than the tap day."""
    if op.habit_id is None:
        return None

    habit = get_habit_or_raise(conn, op.habit_id)
    area_id = habit["area_id"]
    area_label = get_area(conn, area_id)["label"] if area_id else "Unknown Area"

    prompt = (
        f"🎤 \"{transcript}\"\n\n"
        f"Mark {habit['name']} ({area_label}) done on {op.completed_on}?"
    )
    return PendingConfirmation(op, prompt, proposed_date=proposed_date)


def build_voice_reading_confirmation(
    conn: sqlite3.Connection, op: ReadingOperation, transcript: str, proposed_date: date | None = None
) -> PendingConfirmation | None:
    """Build a confirmation prompt for a voice Reading, or `None` when the
    target Goal is a guess rather than a fact.

    ⚠️ The certainty test is imported, never re-implemented. A first pass
    carried its own copy here and drifted: it proposed a write to whichever
    Goal the *name* matched while the operation still carried the
    classifier's original `goal_id`, so the prompt promised "Monthly saving Fund"
    and the ✅ then wrote nothing and asked again. 36 D4 requires that
    voice can never propose a write typed capture would refuse, and one
    shared implementation is the only way to keep that true.

    Returning `None` hands the operation back to `_execute_reading`, which
    produces the question -- so the user always gets words, never silence.

    The prompt shows the transcript and the goal name and Area (33 D2 & D3).

    `proposed_date` (ticket 42) carries the date when the operation was
    proposed, used when confirming to write against the proposed day
    rather than the tap day."""
    certain, _siblings = reading_target_is_certain(conn, op)
    if not certain:
        return None

    goal = get_goal_or_raise(conn, op.goal_id)
    area_id = goal["area_id"]
    area_label = get_area(conn, area_id)["label"] if area_id else "Unknown Area"
    unit = Unit(goal["unit"]) if goal["unit"] else Unit.COUNT
    prompt = (
        f"\U0001f3a4 \"{transcript}\"\n\n"
        f"Log {unit.format(op.amount)} {unit.value} for {goal['name']} "
        f"({area_label}) on {op.occurred_on}?"
    )
    return PendingConfirmation(op, prompt, proposed_date=proposed_date)


def build_voice_item_confirmation(
    conn: sqlite3.Connection, op: ItemOperation, transcript: str, proposed_date: date | None = None
) -> PendingConfirmation:
    """Build a confirmation prompt for a voice Item (a Task/Idea/Note).
    Always succeeds.

    The prompt shows the transcript and the resolved item text and Area
    (33 D2 & D3).

    `proposed_date` (ticket 42) carries the date when the operation was
    proposed, used when confirming to write against the proposed day
    rather than the tap day."""
    area_label = _area_label(conn, op.area_id)

    prompt = (
        f"🎤 \"{transcript}\"\n\n"
        f"Capture to {area_label}:\n{op.body}"
    )
    if op.due_date:
        prompt += f"\nDue: {op.due_date}"

    return PendingConfirmation(op, prompt, proposed_date=proposed_date)
