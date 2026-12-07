"""Food capture execution (ticket 34): resolving a `FoodOperation` into up
to two Entries (D2), gating an unknown food behind one OpenRouter lookup
plus a mandatory confirmation (D4), and caching a confirmed unknown food
so it is never looked up twice.

Split from `bot_ops.execute`/`bot_ops.execute_writes` to keep those files
under this project's ~300-line convention, following the same pattern as
`execute_creates.py` / `execute_actions.py` / `execute_voice.py`.

⚠️ **D5 — no new call site.** `_lookup_nutrition` calls the exact same
`ModelCaller` the classifier itself calls (`bot_ops.classifier.
ModelCaller`, threaded down from `bot.py`'s single OpenRouter client) --
never a second HTTP client, dependency, or API key. It fires exactly once
per unknown food, never for a food already in the table.

⚠️ **D1 — the food row is resolved to numbers here, once, at write/lookup
time.** Nothing downstream of this module ever stores a `food_id`; every
write goes through `core.entries.create_entry` with a plain resolved
amount, exactly like every other capture path.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from fractions import Fraction

from bot_ops.classifier import ModelCaller
from bot_ops.operations import FoodOperation
from bot_ops.receipts import PendingConfirmation, Question, Receipt
from bot_ops.execute_food_lookup import build_unknown_food_confirmation, confirm_food_lookup
from bot_ops.execute_food_writes import combine_food_receipts, write_food_entries
from core.food import lookup_by_name_or_alias, resolve_food_to_entries
from core.units import Unit

#: Re-exported so callers keep importing the food entrypoints from one
#: place; the unknown-food half lives in `execute_food_lookup` only to
#: hold both files under the ~300-line convention.
__all__ = [
    "build_known_food_confirmation",
    "build_unknown_food_confirmation",
    "confirm_food_lookup",
    "confirm_known_food",
    "execute_food_operation",
    "resolve_known_food",
]



# ---------------------------------------------------------------------------
# Known food
# ---------------------------------------------------------------------------


def resolve_known_food(
    conn: sqlite3.Connection, food_row: sqlite3.Row, quantity: str
) -> tuple[int, int]:
    resolved = resolve_food_to_entries(conn, food_row["id"], Fraction(quantity))
    if resolved is None:  # pragma: no cover - food soft-deleted between lookup and resolve
        raise ValueError(f"food {food_row['id']} became unavailable mid-resolution")
    return resolved


def build_known_food_confirmation(
    op: FoodOperation,
    food_row: sqlite3.Row,
    calories_amount: int,
    protein_amount: int,
    transcript: str = "",
    proposed_date: date | None = None,
) -> PendingConfirmation:
    """A known food arriving by VOICE still confirms (ticket 33's rule,
    unchanged by D4) -- this is that prompt.

    ⚠️ It shows the **verbatim transcript**, not just the parsed food name.
    An earlier version rendered `op.food_name` under the 🎤, which is the
    classifier's *interpretation* -- and 33 D2 is explicit that a
    confirmation showing only the parsed result cannot catch a
    transcription error, because the parse of a mis-heard sentence looks
    perfectly reasonable. "I ate eight eggs" mis-heard as "I ate eggs"
    parses cleanly either way; only the raw words reveal it.

    `proposed_date` (ticket 42) carries the date when the operation was
    proposed, used when confirming to write against the proposed day
    rather than the tap day."""
    heard = transcript.strip() or op.food_name
    prompt = (
        f'🎤 "{heard}"\n\n'
        f"Log {op.quantity} × {food_row['name']} ({food_row['portion']}): "
        f"{Unit.CALORIES.format(calories_amount)} cal, "
        f"{Unit.GRAMS.format(protein_amount)} g protein?"
    )
    return PendingConfirmation(op, prompt, proposed_date=proposed_date)


def confirm_known_food(conn: sqlite3.Connection, op: FoodOperation, today: date) -> Receipt:
    """Re-resolves by name at confirm time (the same deterministic lookup
    `execute_food` already performed to build the prompt) rather than
    threading a food_id through the pending operation -- one less field to
    keep frozen-dataclass-consistent, and the food table does not change
    between a propose and a confirm in this single-user app."""
    food_row = lookup_by_name_or_alias(conn, op.food_name)
    if food_row is None:
        raise ValueError(f"food {op.food_name!r} is no longer in the food table")
    calories_amount, protein_amount = resolve_known_food(conn, food_row, op.quantity)
    receipts = write_food_entries(
        conn, food_row["name"], op.quantity, calories_amount, protein_amount,
        date.fromisoformat(op.occurred_on), today, food_id=food_row["id"],
    )
    return combine_food_receipts(receipts)



# ---------------------------------------------------------------------------
# Dispatch
# ---------------------------------------------------------------------------


def execute_food_operation(
    conn: sqlite3.Connection,
    op: FoodOperation,
    today: date,
    from_voice: bool,
    call_model: ModelCaller | None,
    transcript: str = "",
    *,
    food_model: ModelCaller | None = None,
) -> Receipt | PendingConfirmation | Question:
    """The one entrypoint `bot_ops.execute.execute_operations` calls for a
    `FoodOperation`. Returns one Receipt (typed or confirmed capture of a
    KNOWN food -- lands immediately, 0-2 Entries combined into one message),
    a `PendingConfirmation` (voice capture of a known food per ticket 33's
    unchanged rule, or ANY capture of an unknown food per D4), or a
    `Question` when the nutrition lookup failed and the user has to supply
    the numbers."""
    food_row = lookup_by_name_or_alias(conn, op.food_name)

    if food_row is None:
        return build_unknown_food_confirmation(
            op, call_model, transcript, proposed_date=today, food_model=food_model
        )

    calories_amount, protein_amount = resolve_known_food(conn, food_row, op.quantity)

    if from_voice:
        return build_known_food_confirmation(
            op, food_row, calories_amount, protein_amount, transcript, proposed_date=today
        )

    receipts = write_food_entries(
        conn, food_row["name"], op.quantity, calories_amount, protein_amount,
        date.fromisoformat(op.occurred_on), today, food_id=food_row["id"],
    )
    return combine_food_receipts(receipts)
