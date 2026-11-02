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

⚠️ **xp_high_water and coaching-note regeneration (tickets 26/27/30).**
`create_entry`/`void_entry` call `core.repair_hooks.on_backfill`/
`on_correction` -- ADVANCE (may only rise) vs. CORRECTION (may fall) --
mirroring the `best_streak` routing exactly. Unlike `core.habit_log`/
`core.habits`/`core.allowance_log`/`core.allowances`, this module has no
`core.economy.level` import-cycle constraint at all (`core.economy.level`'s
own chain never reaches `core.entries` -- Entry rows are read by
`core.allowance_log` directly via SQL, not through this module's
functions), so `core.repair_hooks` is imported at ordinary module scope
below with no need for a deferred import.

⚠️ No wall-clock calls anywhere in this module -- every function that
needs "today" takes it as an explicit `today` parameter.
"""
from __future__ import annotations

import re
import sqlite3
from collections.abc import Sequence
from datetime import date

from core.allowances import get_live_allowance_or_raise
from core.repair_hooks import on_backfill, on_correction
from core.sources import Source
from core.units import Unit


def create_entry(
    conn: sqlite3.Connection,
    amount: int,
    unit: Unit,
    occurred_on: date,
    allowance_ids: Sequence[int],
    today: date,
    note: str | None = None,
    *,
    source: Source,
    log_group: str | None = None,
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
    if amount < 0:
        # ⚠️ A negative Entry manufactures budget out of nothing. Proven:
        # a $50.00 weekly Cap with $20.00 spent reads `remaining = 3000`;
        # adding a `-30.00` Entry leaves `remaining = 6000` -- ABOVE the
        # Allowance's own bound. Because `Remaining`, Breach, the streak
        # and the whole XP economy are folds over this log (LVTM-0006),
        # one stray minus sign silently defeats every Cap in the system
        # and re-prices history with it.
        #
        # Guarded here in `core`, not in the HTTP route, because the
        # Telegram classifier writes Entries through this same function
        # and a spoken "minus thirty" must not get in either.
        #
        # ⚠️ Deliberately NOT the same thing as `Unit.parse` accepting a
        # negative (it does, and is tested to): a *reading* can legitimately
        # fall (`core.goal_readings`), and a bound can be corrected
        # downward. Only an Entry -- a record of consumption or
        # contribution that already happened -- cannot be negative. To undo
        # one, void it (`void_entry`); to say it was always wrong, correct
        # it. Those are the two acts LVTM-0025 provides, and neither is
        # "log the opposite".
        raise ValueError(
            f"an Entry amount must not be negative (got {amount}) -- void or "
            "correct the original Entry instead of logging its opposite"
        )
    if occurred_on > today:
        # ⚠️ `core.habit_log.log_completion` and `core.goal_readings.add_reading`
        # have always refused a future date; this function did not, and the
        # asymmetry was invisible until ticket 40 started printing the date on
        # the receipt -- a future Entry came back labelled "(backfilled)",
        # which is the opposite of what happened.
        #
        # The label was the symptom. The defect is that an Entry consumed a
        # period that has not occurred: `Remaining`, Breach and the XP fold
        # all read the Entry log by `occurred_on`, so a date the classifier
        # mis-resolved ("next Tuesday") silently spends a future week's
        # budget and can book a Breach for a period nobody has lived.
        #
        # Guarded here rather than at the receipt, because the bot, the API
        # and `scripts/` all write through this one function.
        raise ValueError("cannot log an Entry for a future date")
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
            "INSERT INTO entry (amount, unit, occurred_on, note, source, log_group) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (amount, unit.value, occurred_on.isoformat(), note, source.value, log_group),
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

    on_backfill(conn, today, occurred_on)
    return entry_id


def void_entry(conn: sqlite3.Connection, entry_id: int, today: date) -> list[int]:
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
        "SELECT id, occurred_on, log_group FROM entry WHERE id = ? AND voided_at IS NULL",
        (entry_id,),
    ).fetchone()
    if row is None:
        raise ValueError(f"no live entry id={entry_id}")

    # ⚠️ Ticket 107. One food capture writes two or three Entries -- the
    # calories, the protein, and any linked COUNT. They are one ACT, so
    # undoing it must undo all of them; voiding only the row the user
    # happened to tap left the other two on the day and the gauges
    # disagreeing with each other.
    #
    # ⚠️ The `IS NOT NULL` guard is load-bearing. Every pre-0028 Entry and
    # every manual single-Allowance one carries NULL, and `log_group =
    # NULL` would match none of them in SQL -- but a careless rewrite to
    # `IS` semantics would match them ALL and void the entire history on
    # one tap.
    group = row["log_group"]
    if group is not None:
        siblings = [
            int(r["id"])
            for r in conn.execute(
                "SELECT id FROM entry WHERE log_group = ? AND voided_at IS NULL",
                (group,),
            )
        ]
    else:
        siblings = [entry_id]

    linked_allowance_ids = [
        r["allowance_id"]
        for r in conn.execute(
            f"SELECT DISTINCT allowance_id FROM entry_allowance "
            f"WHERE entry_id IN ({','.join('?' * len(siblings))})",
            siblings,
        ).fetchall()
    ]

    conn.execute(
        f"UPDATE entry SET voided_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') "
        f"WHERE id IN ({','.join('?' * len(siblings))})",
        siblings,
    )
    conn.commit()

    from core.allowance_log import _apply_correction_best_streak

    for allowance_id in linked_allowance_ids:
        _apply_correction_best_streak(conn, allowance_id, today)

    # The same Correction routing this function's docstring already
    # argues for `best_streak`, applied to the other stored high-water
    # mark: voiding an Entry can flip a MET period to FAILED, removing an
    # earned event that was propping up `xp_high_water`, so the Level
    # must be allowed to fall with it (LVTM-0025/LVTM-0027). Priced at
    # the Entry's own `occurred_on`, never `today` -- the repaired month
    # is the one the Entry belonged to, which is what the coaching-note
    # regeneration needs to re-read.
    on_correction(conn, today, date.fromisoformat(row["occurred_on"]))
    # ⚠️ Returns what was ACTUALLY voided, which for a food log is two or
    # three rows, not one. The caller needs it to say so -- a UI that
    # reported "removed" after silently taking three gauges down would be
    # the same surprise in the opposite direction.
    return sorted(siblings)


def list_entries_on(conn: sqlite3.Connection, day: date) -> list[dict[str, object]]:
    """Every live Entry that occurred on `day`, with the Allowances it
    counted against.

    ⚠️ Read-only, and deliberately returns the Entries themselves rather
    than a total. `Remaining` is a fold and already has a home; this
    exists so a person can audit *what* was logged, which is a different
    question from *how much is left* -- and the one you need when a
    number looks wrong and you want to find the row that caused it.
    """
    rows = conn.execute(
        """
        SELECT e.id, e.amount, e.unit, e.note, e.created_at,
               a.id AS allowance_id, a.name AS allowance_name
        FROM entry_live e
        JOIN entry_allowance ea ON ea.entry_id = e.id
        JOIN allowance a ON a.id = ea.allowance_id
        WHERE e.occurred_on = ?
        ORDER BY e.id, a.id
        """,
        (day.isoformat(),),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "amount": r["amount"],
            "unit": r["unit"],
            "note": r["note"],
            "created_at": r["created_at"],
            "allowance_id": r["allowance_id"],
            "allowance_name": r["allowance_name"],
        }
        for r in rows
    ]


# The food path writes its Entries with a `"<qty> x <food name>"` note
# (`bot_ops.execute_food_writes`). That note is the ONLY link back to the
# food, because ticket 34 D1 deliberately refused a `food_id` column on
# `entry` -- an Entry stores the amount it resolved, never a pointer the
# fold would dereference later. So the note is parsed here, in one place,
# rather than in the client.
_FOOD_NOTE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*x\s+(.+?)\s*$", re.IGNORECASE)


def nutrition_logged_on(conn: sqlite3.Connection, day: date) -> list[dict[str, object]]:
    """What was eaten on `day`, one row per food, with totals.

    ⚠️ Only nutrition. A day's Entry log also carries fluids, coffee
    counts and toothbrushings, and listing all of it made the view too
    noisy to check against what you remember eating -- which is the only
    reason it exists.

    Eating the same food twice gives ONE row with `quantity: 2` and the
    summed calories and protein, rather than two rows to add up by eye.
    """
    rows = conn.execute(
        """
        SELECT amount, unit, note FROM entry_live
        WHERE occurred_on = ? AND note IS NOT NULL AND unit IN ('CALORIES', 'GRAMS')
        ORDER BY id
        """,
        (day.isoformat(),),
    ).fetchall()

    totals: dict[str, dict[str, float]] = {}
    order: list[str] = []
    for row in rows:
        match = _FOOD_NOTE.match(row["note"])
        if match is None:
            # A hand-written note that is not a food capture. Skipping it
            # is right: this view answers "what did I eat", and a note
            # reading "Decaf" on a COUNT Entry is not an answer to it.
            continue
        quantity, name = float(match.group(1)), match.group(2)
        if name not in totals:
            totals[name] = {"quantity": 0.0, "calories": 0, "protein_g": 0}
            order.append(name)
        bucket = totals[name]
        if row["unit"] == "CALORIES":
            # Quantity is counted once per capture, and a capture always
            # writes its calories -- counting it on the protein row too
            # would double every food that has both.
            bucket["quantity"] += quantity
            bucket["calories"] += row["amount"]
        else:
            bucket["protein_g"] += row["amount"]

    return [
        {
            "food": name,
            "quantity": totals[name]["quantity"],
            "calories": int(totals[name]["calories"]),
            "protein_g": int(totals[name]["protein_g"]),
        }
        for name in order
    ]
