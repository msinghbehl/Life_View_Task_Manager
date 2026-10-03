"""The food write helpers shared by the known- and unknown-food paths.

Extracted so `execute_food.py` (known food + entrypoint) and
`execute_food_lookup.py` (unknown food) can both use them without
importing each other -- these are the ONE implementation of a food write,
per ticket 33's rule that each write has exactly one implementation.
"""
from __future__ import annotations

import sqlite3
import uuid
from datetime import date
from fractions import Fraction

from bot_ops.receipts import Receipt
from core.allowance_log import remaining
from core.allowances import get_allowance_or_raise, started_by
from core.entries import create_entry
from core.food_allowances import allowance_units_for_food
from core.sources import Source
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
    food_id: int | None = None,
) -> list[Receipt]:
    """Write the Entries this food produces -- one CALORIES, one GRAMS,
    each resolved against the LIVE Allowances for its own unit
    independently, plus one per Allowance the food is explicitly LINKED
    to (`core.food_allowances`, ticket 97). A unit with no live Allowance
    is skipped silently: that is not a partial failure, it is "that isn't
    tracked here" (D2), and an Entry is never written against zero
    Allowances (04 D2).

    ⚠️ `food_id` is optional only because the unknown-food path resolves
    numbers before it has a row. A food that HAS a row always passes it;
    omitting it silently skips every link the food declares, which is
    precisely the omission ticket 97 exists to close."""
    receipts: list[Receipt] = []
    note = f"{quantity_text} x {food_label}"
    # ⚠️ Ticket 107. One capture, one group -- stamped HERE, at the one
    # place a food write happens, so the calories, the protein and every
    # linked COUNT share it and `core.entries.void_entry` can undo the
    # whole act. Without it, removing a logged item removed a third of
    # it and left the gauges disagreeing.
    log_group = uuid.uuid4().hex

    nutrition = ((calories_amount, Unit.CALORIES), (protein_amount, Unit.GRAMS))
    for amount, unit in nutrition:
        allowance_ids = _live_allowance_ids_for_unit(conn, unit, occurred_on)
        if not allowance_ids:
            continue
        entry_id = create_entry(
            conn, amount, unit, occurred_on, allowance_ids, today,
            note=note, source=Source.BOT, log_group=log_group,
        )
        names = []
        lines = []
        for allowance_id in allowance_ids:
            allowance = get_allowance_or_raise(conn, allowance_id)
            names.append(allowance["name"])
            rem = remaining(conn, allowance_id, today)
            lines.append(f"{allowance['name']}  {unit.format(rem)} left")
        header = f"✅ Entry #{entry_id} {unit.format(amount)} {unit.value} → {', '.join(names)}"
        receipts.append(Receipt(header + "\n" + "\n".join(lines), "entry", entry_id))

    # ⚠️ The links the FOOD declares, never a unit sweep. A COUNT
    # Allowance cannot be resolved from its unit the way calories can --
    # `Coffee` and `Brushing` are both COUNT/day -- so sweeping COUNT the
    # way the loop above sweeps CALORIES would post every coffee against
    # brushing too. Only an explicit link writes here.
    receipts.extend(
        _write_linked_entries(conn, food_id, quantity_text, note, occurred_on, today, log_group)
    )
    return receipts


def _write_linked_entries(
    conn: sqlite3.Connection,
    food_id: int | None,
    quantity_text: str,
    note: str,
    occurred_on: date,
    today: date,
    log_group: str | None = None,
) -> list[Receipt]:
    """One Entry per Allowance this food declares a link to, scaled by
    the logged quantity. Skips a link whose Allowance has not started by
    `occurred_on`, for the identical reason
    `_live_allowance_ids_for_unit` does."""
    if food_id is None:
        return []
    receipts: list[Receipt] = []
    for allowance_id, unit, amount in allowance_units_for_food(conn, food_id, Fraction(quantity_text)):
        if not started_by(conn, [allowance_id], occurred_on):
            continue
        if amount == 0:
            continue
        entry_id = create_entry(
            conn, amount, unit, occurred_on, (allowance_id,), today,
            note=note, source=Source.BOT, log_group=log_group,
        )
        allowance = get_allowance_or_raise(conn, allowance_id)
        rem = remaining(conn, allowance_id, today)
        header = f"✅ Entry #{entry_id} {unit.format(amount)} {unit.value} → {allowance['name']}"
        receipts.append(
            Receipt(f"{header}\n{allowance['name']}  {unit.format(rem)} left", "entry", entry_id)
        )
    return receipts


def combine_food_receipts(receipts: list[Receipt]) -> Receipt:
    """A food can write up to two Entries (D2) -- combine them into one
    receipt rather than sending multiple Telegram messages for a single
    food capture. Used by both the typed (immediate) and voice (confirmed)
    known-food paths (ticket 43 D3)."""
    if not receipts:
        return Receipt("🍽 Logged — nothing counted toward any live Allowance.")
    text = "\n\n".join(r.text for r in receipts)
    return Receipt(text, receipts[0].entity_table, receipts[0].entity_id)
