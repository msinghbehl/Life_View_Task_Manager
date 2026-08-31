"""The Allowance Entry log -- append-only, voidable, many-to-many with
Allowances (ticket 24; CONTEXT.md "Entry").

Split out of `core.allowances` purely to keep each file under this
project's ~300-line convention, the same way Pauses and the folds were
split into `core.allowance_log` -- the seam is "entity + bound
Version" vs. "the Entry log" vs. "Pauses and the read-side folds", not
an ownership boundary of any kind. This module depends on
`core.allowances` (for `get_live_allowance_or_raise`), so
`core.allowances` cannot import back from here without a real circular
import; callers must import `create_entry`/`void_entry` from this
module directly.

Nothing here stores `Remaining` or `best_streak` (LVTM-0006). Voiding
an Entry re-folds `best_streak` through the Correction path
(`_apply_correction_best_streak`), never `_advance_best_streak` --
voiding asserts the Entry should never have counted at all, which is a
Correction-shaped claim (LVTM-0025), not a Backfill.

⚠️ No wall-clock calls anywhere in this module -- every function that
needs "today" takes it as an explicit `today` parameter.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from datetime import date

from core.allowances import get_live_allowance_or_raise
from core.units import Unit


def create_entry(
    conn: sqlite3.Connection,
    amount: int,
    unit: Unit,
    occurred_on: date,
    allowance_ids: Sequence[int],
    today: date,
    note: str | None = None,
) -> int:
    """Record an Entry against one or more Allowances -- never an Item,
    and never against zero Allowances (CONTEXT.md "Entry"): there is no
    `Unsorted`-style fallback, since `Remaining` is a fold and an
    unplaced Entry would make the gauge silently wrong.

    Every linked Allowance's unit must match `unit` -- an Entry has a
    single amount+unit, and comparing it against a bound denominated in
    a different unit would be silently meaningless arithmetic. This
    check is not spelled out verbatim in the ticket; it is a
    deliberate, conservative addition (see the phase report).

    `allowance_ids` is de-duplicated up front, order-preserving: a
    caller naming the same Allowance twice (plausible if two different
    resolved names collapse to one underlying row) is a harmless
    no-op -- "this Entry counts against Allowance 7" doesn't become
    truer by saying it twice, and the raw duplicate used to reach
    `entry_allowance`'s `(entry_id, allowance_id)` primary key and raise
    `sqlite3.IntegrityError` on the second insert.

    The `entry` row and every `entry_allowance` row are written inside
    one `with conn:` block, so *any* failure partway through -- the
    duplicate case above, or a future FK violation / constraint this
    docstring hasn't thought of -- rolls back the whole write instead of
    leaving a durable phantom `entry` row with no linked Allowance for
    some later, unrelated `commit()` on this connection to make
    permanent."""
    if isinstance(amount, bool) or not isinstance(amount, int):
        raise TypeError(f"amount must be int, got {type(amount).__name__}")
    if not allowance_ids:
        raise ValueError(
            "an Entry must name at least one Allowance -- there is no "
            "Unsorted-style fallback (CONTEXT.md 'Allowance')"
        )

    deduped_allowance_ids = list(dict.fromkeys(allowance_ids))

    for allowance_id in deduped_allowance_ids:
        allowance = get_live_allowance_or_raise(conn, allowance_id)
        if allowance["unit"] != unit.value:
            raise ValueError(
                f"Entry unit {unit.value} does not match allowance "
                f"{allowance_id}'s unit {allowance['unit']}"
            )

    with conn:
        cursor = conn.execute(
            "INSERT INTO entry (amount, unit, occurred_on, note) VALUES (?, ?, ?, ?)",
            (amount, unit.value, occurred_on.isoformat(), note),
        )
        entry_id = cursor.lastrowid
        if entry_id is None:
            raise RuntimeError("INSERT into entry did not produce a row id")

        for allowance_id in deduped_allowance_ids:
            conn.execute(
                "INSERT INTO entry_allowance (entry_id, allowance_id) VALUES (?, ?)",
                (entry_id, allowance_id),
            )

    # Imported here, not at module scope, to avoid a cross-module import
    # cycle: core.allowance_log imports core.allowances for bound lookups.
    from core.allowance_log import _advance_best_streak

    for allowance_id in deduped_allowance_ids:
        _advance_best_streak(conn, allowance_id, today)
    return entry_id


def void_entry(conn: sqlite3.Connection, entry_id: int, today: date) -> None:
    """Void an Entry (CONTEXT.md "Void") -- never hard-deleted. Every
    Allowance it was linked to re-folds `Remaining` and `best_streak`
    from here on; voiding moves both linked gauges back fully, never
    fractionally.

    Routed through the Correction path (`_apply_correction_best_streak`),
    not `_advance_best_streak`, for the same reason
    `core.habit_log.void_completion` is: voiding asserts this Entry
    should never have counted at all -- "the past was different"
    (LVTM-0025) -- so it must be allowed to lower `best_streak`, exactly
    like a bound Correction. A Backfill only ever *adds* a missing
    Entry, so it stays held-never-lowered; a void does the opposite
    kind of edit and needs the opposite rule."""
    row = conn.execute(
        "SELECT id FROM entry WHERE id = ? AND voided_at IS NULL", (entry_id,)
    ).fetchone()
    if row is None:
        raise ValueError(f"no live entry id={entry_id}")

    linked_allowance_ids = [
        r["allowance_id"]
        for r in conn.execute(
            "SELECT allowance_id FROM entry_allowance WHERE entry_id = ?", (entry_id,)
        ).fetchall()
    ]

    conn.execute(
        "UPDATE entry SET voided_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
        (entry_id,),
    )
    conn.commit()

    from core.allowance_log import _apply_correction_best_streak

    for allowance_id in linked_allowance_ids:
        _apply_correction_best_streak(conn, allowance_id, today)
