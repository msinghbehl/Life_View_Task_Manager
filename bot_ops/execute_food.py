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

import json
import sqlite3
from datetime import date
from fractions import Fraction

from bot_ops.classifier import ModelCaller
from bot_ops.operations import FoodLookupProposal, FoodOperation
from bot_ops.receipts import PendingConfirmation, Question, Receipt
from core.allowance_log import remaining
from core.allowances import get_allowance_or_raise
from core.entries import create_entry
from core.food import create_food, lookup_by_name_or_alias, resolve_food_to_entries, round_half_up
from core.units import Unit


def _live_allowance_ids_for_unit(conn: sqlite3.Connection, unit: Unit) -> tuple[int, ...]:
    """Every live Allowance denominated in `unit` -- resolved independently
    per unit (D2), never assuming a food's two nutrients share one
    Allowance."""
    rows = conn.execute(
        "SELECT id FROM allowance_live WHERE unit = ? ORDER BY id", (unit.value,)
    ).fetchall()
    return tuple(row["id"] for row in rows)


def _write_food_entries(
    conn: sqlite3.Connection,
    food_label: str,
    quantity_text: str,
    calories_amount: int,
    protein_amount: int,
    occurred_on: date,
    today: date,
) -> list[Receipt]:
    """Write up to two Entries (D2) -- one CALORIES, one GRAMS -- each
    resolved against the LIVE Allowances for its own unit independently.
    A unit with no live Allowance is skipped silently: that is not a
    partial failure, it is "that isn't tracked here" (D2), and an Entry is
    never written against zero Allowances (04 D2)."""
    receipts: list[Receipt] = []
    note = f"{quantity_text} x {food_label}"

    for amount, unit in ((calories_amount, Unit.CALORIES), (protein_amount, Unit.GRAMS)):
        allowance_ids = _live_allowance_ids_for_unit(conn, unit)
        if not allowance_ids:
            continue
        entry_id = create_entry(conn, amount, unit, occurred_on, allowance_ids, today, note=note)
        names = []
        lines = []
        for allowance_id in allowance_ids:
            allowance = get_allowance_or_raise(conn, allowance_id)
            names.append(allowance["name"])
            rem = remaining(conn, allowance_id, today)
            lines.append(f"{allowance['name']}  {unit.format(rem)} left")
        header = f"✅ Entry #{entry_id} {unit.format(amount)} {unit.value} → {', '.join(names)}"
        receipts.append(Receipt(header + "\n" + "\n".join(lines), "entry", entry_id))
    return receipts


def combine_food_receipts(receipts: list[Receipt]) -> Receipt:
    """`confirm_operation` must return exactly one `Receipt`, but a food
    can write up to two Entries (D2) -- combined here into one reply
    rather than inventing a second return shape. The immediate (typed,
    known-food) path does not use this: it extends `ExecutionResult.
    receipts` directly, so each Entry still gets its own Telegram
    message, same as every other multi-Entry capture."""
    if not receipts:
        return Receipt("🍽 Logged — nothing counted toward any live Allowance.")
    text = "\n\n".join(r.text for r in receipts)
    return Receipt(text, receipts[0].entity_table, receipts[0].entity_id)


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
    op: FoodOperation, food_row: sqlite3.Row, calories_amount: int, protein_amount: int
) -> PendingConfirmation:
    """A known food arriving by VOICE still confirms (ticket 33's rule,
    unchanged by D4) -- this is that prompt."""
    prompt = (
        f'🎤 "{op.food_name}"\n\n'
        f"Log {op.quantity} × {food_row['name']} ({food_row['portion']}): "
        f"{Unit.CALORIES.format(calories_amount)} cal, "
        f"{Unit.GRAMS.format(protein_amount)} g protein?"
    )
    return PendingConfirmation(op, prompt)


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
    receipts = _write_food_entries(
        conn, food_row["name"], op.quantity, calories_amount, protein_amount,
        date.fromisoformat(op.occurred_on), today,
    )
    return combine_food_receipts(receipts)


# ---------------------------------------------------------------------------
# Unknown food -- one OpenRouter lookup, then a mandatory confirmation (D4/D5)
# ---------------------------------------------------------------------------


def _build_lookup_prompt(food_name: str, quantity: str) -> str:
    return f"""Estimate nutrition for a personal food-logging bot. Reply with
ONLY a single JSON object of this shape:

{{"portion": str, "calories": int, "protein_mg": int}}

- "portion" MUST name a concrete, named serving size (e.g. "1 medium
  banana", "100g cooked breast") -- never a bare food name with no
  portion, since an unnamed quantity is the single largest source of
  wrong nutrition data.
- "calories" is the WHOLE-CALORIE count for exactly that one portion.
- "protein_mg" is the protein in MILLIGRAMS for exactly that one portion
  (milligrams, not grams -- more precision than the display unit, so
  later rounding happens once, not per-unit).

Food: {food_name!r}. The user is logging a quantity of {quantity} of it.
"""


LOOKUP_MAX_ATTEMPTS = 2


def _lookup_nutrition(
    food_name: str, quantity: str, call_model: ModelCaller
) -> dict[str, object] | None:
    """Up to `LOOKUP_MAX_ATTEMPTS` model calls out, `None` once all have
    failed -- matching `bot_ops.classifier.classify`'s own retry shape
    rather than inventing a second one.

    ⚠️ Returns `None` instead of raising. `bot.py`'s poller isolates a
    raising update (`except Exception` around `_dispatch_update`) and
    advances the offset, which means an exception here reaches the user
    as **complete silence** -- no receipt, no error, nothing. For a
    capture path used several times a day at mealtimes, silence is
    indistinguishable from success, and the user would reasonably assume
    the food was logged. So a failed lookup must come back as a Question
    the caller can voice (04 D2's "ask instead of guessing"), never as an
    exception.
    """
    for _attempt in range(LOOKUP_MAX_ATTEMPTS):
        try:
            raw = call_model(_build_lookup_prompt(food_name, quantity))
            payload = json.loads(raw)
            if not isinstance(payload, dict):
                raise ValueError("food lookup response was not a JSON object")
            portion = str(payload["portion"]).strip()
            if not portion:
                raise ValueError("food lookup returned an empty portion")
            calories = int(payload["calories"])
            protein_mg = int(payload["protein_mg"])
            if calories < 0 or protein_mg < 0:
                raise ValueError("food lookup returned a negative amount")
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            continue
        return {"portion": portion, "calories": calories, "protein_mg": protein_mg}
    return None


def build_unknown_food_confirmation(
    op: FoodOperation, call_model: ModelCaller | None
) -> PendingConfirmation | Question:
    """D4: an unknown food is proposed, never written on the model's own
    say-so. Performs the ONE lookup call this proposal needs (D5) and
    shows the numbers, the assumed portion, and that it came from a
    lookup -- never anything a ✅ tap has not first seen in full.

    Returns a **Question** when the lookup fails outright, so the capture
    still gets an answer the user can act on instead of vanishing."""
    if call_model is None:
        raise ValueError("an unknown food capture needs a model caller to look it up")
    lookup = _lookup_nutrition(op.food_name, op.quantity, call_model)
    if lookup is None:
        return Question(
            f'❓ I could not look up "{op.food_name}". Tell me its calories and '
            f"protein per portion and I will remember it.",
            op,
        )
    proposal = FoodLookupProposal(
        food_name=op.food_name,
        quantity=op.quantity,
        occurred_on=op.occurred_on,
        portion=str(lookup["portion"]),
        calories=int(lookup["calories"]),
        protein_mg=int(lookup["protein_mg"]),
    )
    calories_amount, protein_amount = _resolve_lookup_amounts(proposal)
    per_portion_protein_g = round_half_up(Fraction(int(lookup["protein_mg"]), 1000))
    prompt = (
        f'🍽 "{op.food_name}" ({op.quantity}×) — not in your food table.\n'
        f"  Looked up (per {lookup['portion']}): {lookup['calories']} cal, "
        f"{per_portion_protein_g} g protein\n"
        f"  Total for {op.quantity}×: {Unit.CALORIES.format(calories_amount)} cal, "
        f"{Unit.GRAMS.format(protein_amount)} g protein\n"
        "  Log it, and remember it for next time?"
    )
    return PendingConfirmation(proposal, prompt)


def _resolve_lookup_amounts(proposal: FoodLookupProposal) -> tuple[int, int]:
    """The same multiply-then-round-once math `core.food.
    resolve_food_to_entries` performs against a stored row (D3), applied
    here against a not-yet-stored lookup result -- kept in lock-step by
    both calling the same `core.food.round_half_up`."""
    qty = Fraction(proposal.quantity)
    calories_amount = round_half_up(Fraction(proposal.calories) * qty)
    protein_amount = round_half_up((Fraction(proposal.protein_mg) * qty) / 1000)
    return (calories_amount, protein_amount)


def confirm_food_lookup(conn: sqlite3.Connection, proposal: FoodLookupProposal, today: date) -> Receipt:
    """The ✅ half of D4: writes the Entries AND inserts the food row, so
    the same name never triggers a second lookup (D4/D5's whole cost
    argument)."""
    calories_amount, protein_amount = _resolve_lookup_amounts(proposal)
    create_food(
        conn,
        name=proposal.food_name,
        portion=proposal.portion,
        calories=proposal.calories,
        protein_mg=proposal.protein_mg,
    )
    receipts = _write_food_entries(
        conn, proposal.food_name, proposal.quantity, calories_amount, protein_amount,
        date.fromisoformat(proposal.occurred_on), today,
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
) -> list[Receipt] | PendingConfirmation | Question:
    """The one entrypoint `bot_ops.execute.execute_operations` calls for a
    `FoodOperation`. Returns a list of Receipts (typed capture of a KNOWN
    food -- lands immediately, 0-2 Entries), a `PendingConfirmation` (voice
    capture of a known food per ticket 33's unchanged rule, or ANY capture
    of an unknown food per D4), or a `Question` when the nutrition lookup
    failed and the user has to supply the numbers."""
    food_row = lookup_by_name_or_alias(conn, op.food_name)

    if food_row is None:
        return build_unknown_food_confirmation(op, call_model)

    calories_amount, protein_amount = resolve_known_food(conn, food_row, op.quantity)

    if from_voice:
        return build_known_food_confirmation(op, food_row, calories_amount, protein_amount)

    return _write_food_entries(
        conn, food_row["name"], op.quantity, calories_amount, protein_amount,
        date.fromisoformat(op.occurred_on), today,
    )
