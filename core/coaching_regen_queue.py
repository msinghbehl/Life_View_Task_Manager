"""The write side of the coaching-note regeneration queue (ticket 30) --
closes the gap `notifier_ops.coaching`'s own module docstring and
migration `0016_coaching_note_regen_queue.sql`'s header both flag: a
Correction or Backfill landing on a day inside a month that already has
a generated coaching note must append a row here, and nothing in this
codebase's write paths did.

⚠️ **Why this lives in `core/`, not `notifier_ops/coaching.py`, even
though the table and its drain (`process_due_regenerations`) are owned
there.** `notifier_ops` imports extensively from `core`
(`core.economy_fold`, `core.economy_level`, `core.coaching_note`, ...) --
a one-way dependency this codebase already establishes throughout
`notifier_ops`/`bot_ops`. `core` importing back from `notifier_ops`, even
a deferred/function-local import, would invert that direction and,
transitively, close a real cycle: `core.habit_log` (a Correction/Backfill
write path) -> `notifier_ops.coaching` -> `core.economy_level` ->
`core.economy_fold` -> `core.economy_habit_units` -> `core.habit_log`.
`core` write paths therefore never import `notifier_ops` at all; this
module reimplements the one plain `INSERT`
`notifier_ops.coaching.queue_regeneration` performs against the identical
`coaching_note_regen_queue` table, so "every rule has exactly one
implementation" still holds for the actual *generation*/*drain* logic
(which stays solely in `notifier_ops.coaching`) -- only the trivial
`period_key` string format (`YYYY-MM`, zero domain judgment in it) and
the plain INSERT are duplicated, mirroring
`core.economy_allowance_units._period_for`'s own documented precedent for
this exact shape of trade-off ("reimplemented rather than importing
another module's helper, since reaching across the boundary is worse
than a few lines of pure arithmetic with no domain judgment in it").

⚠️ **Dedup lives here, not in the queue table's own module.**
`notifier_ops.coaching.queue_regeneration`/`pending_regenerations`/
`process_due_regenerations` perform no dedup at all -- two unprocessed
rows for the same `period_key` would drain into two separately generated
notes, appended twice, for what was really one repair.
`queue_regeneration_if_needed` below is therefore the only writer any
`core` write path should ever call: it checks for an already-pending row
for the same `period_key` first, and also skips entirely when no note
has ever been generated for that month yet -- a month never generated
has nothing to regenerate, and `notifier_ops.coaching
.should_generate_coaching_note` will create its first note in the
ordinary way once that month actually closes. This "does a note exist"
gate is also what makes every call site below safe to fire
unconditionally, on every write, ordinary or repaired alike: an ordinary
same-month write's month never has a note yet (it has not closed), so
the gate no-ops for it with no separate "was this actually a Backfill"
branch needed at each call site.

⚠️ No wall-clock calls -- `requested_at` is left to the column's own
`DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))`, exactly the way
`voided_at`/`deleted_at` timestamps are populated elsewhere in this
schema (see e.g. `core.habit_log.void_completion`) -- this is
administrative bookkeeping ("when was this requested"), never a business
date `period_key` or any fold reads, so it is exempt from the "no wall
clock" convention that governs business dates like `completed_on`.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.coaching_note import latest_coaching_note_for
from core.periods import calendar_month_period


def period_key_for(month_start: date) -> str:
    """`YYYY-MM` -- the identical, trivial format
    `notifier_ops.coaching.period_key_for` uses. Duplicated rather than
    imported (see module docstring) since it is pure string formatting
    with zero domain judgment in it."""
    return f"{month_start.year:04d}-{month_start.month:02d}"


def _month_start(d: date) -> date:
    return d.replace(day=1)


def _next_month_start(month_start: date) -> date:
    """The 1st of the month after `month_start` -- `calendar_month_period`
    already computes exactly this as its own `.end + 1 day`, reused
    rather than re-deriving the December-rollover arithmetic a second
    time."""
    return calendar_month_period(month_start).end + timedelta(days=1)


def queue_regeneration_if_needed(conn: sqlite3.Connection, repaired_on: date) -> None:
    """Enqueue "regenerate the coaching note for the month containing
    `repaired_on`" -- a no-op (not an error) when that month never had a
    note generated in the first place, or when a regeneration for it is
    already pending (see module docstring for both gates). Every
    Correction/Backfill write path in `core/` that can move a *closed*
    period's priced XP calls this once per affected date."""
    month_start = _month_start(repaired_on)
    period_key = period_key_for(month_start)

    if latest_coaching_note_for(conn, period_key) is None:
        return

    already_pending = conn.execute(
        "SELECT id FROM coaching_note_regen_queue WHERE period_key = ? AND processed_at IS NULL",
        (period_key,),
    ).fetchone()
    if already_pending is not None:
        return

    conn.execute(
        "INSERT INTO coaching_note_regen_queue (period_key) VALUES (?)",
        (period_key,),
    )
    conn.commit()


def queue_regeneration_for_range(
    conn: sqlite3.Connection, start: date, end_exclusive: date, today: date
) -> None:
    """`queue_regeneration_if_needed` for every calendar month a repair's
    own affected window touches, `[start, end_exclusive)` -- e.g. a
    schedule/bound Version's own coverage span, never "every month this
    Habit/Allowance has ever had" (an unbounded, ever-growing set this
    function deliberately refuses to compute). Silently does nothing for
    an empty or inverted range.

    Clipped at the month containing `today`: a month that has not closed
    yet cannot have a coaching note to regenerate
    (`notifier_ops.coaching.should_generate_coaching_note` only ever
    fires on the 1st, for the month that just closed), so walking into
    the still-open current (or a future) month would just repeat
    `queue_regeneration_if_needed`'s own "no note yet" no-op needlessly."""
    if start >= end_exclusive:
        return
    current_month_start = _month_start(today)
    cursor = _month_start(start)
    # `end_exclusive` names the first day NOT covered by the repair, so
    # the last affected month is the one containing the day just before
    # it.
    last_affected_month = _month_start(end_exclusive - timedelta(days=1))

    while cursor <= last_affected_month and cursor < current_month_start:
        queue_regeneration_if_needed(conn, cursor)
        cursor = _next_month_start(cursor)
