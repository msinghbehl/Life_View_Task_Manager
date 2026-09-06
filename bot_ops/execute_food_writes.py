"""The food write helpers shared by the known- and unknown-food paths.

Extracted so `execute_food.py` (known food + entrypoint) and
`execute_food_lookup.py` (unknown food) can both use them without
importing each other -- these are the ONE implementation of a food write,
per ticket 33's rule that each write has exactly one implementation.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from bot_ops.receipts import Receipt
from core.allowance_log import remaining
from core.allowances import get_allowance_or_raise, started_by
from core.entries import create_entry
from core.units import Unit


def _live_allowance_ids_for_unit(
    conn: sqlite3.Connection, unit: Unit, occurred_on: date
) -> tuple[int, ...]:
    """Every live Allowance denominated in `unit` that has actually
    started by `occurred_on` -- resolved independently per unit (D2),
    never assuming a food's two nutrients share one Allowance.

    ⚠️ The `started_by` filter is load-bearing, not defensive. Without it
    a meal logged the day before an Allowance begins writes the Entry
    (which commits), then raises out of `remaining()` while building the
    receipt -- leaving a phantom row and showing the user nothing at all.
    An Allowance that has not started simply does not govern this food
    yet, which is D2's "skip that unit silently", not a failure."""
    rows = conn.execute(
        "SELECT id FROM allowance_live WHERE unit = ? ORDER BY id", (unit.value,)
    ).fetchall()
    return started_by(conn, [row["id"] for row in rows], occurred_on)


def write_food_entries(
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
        allowance_ids = _live_allowance_ids_for_unit(conn, unit, occurred_on)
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
