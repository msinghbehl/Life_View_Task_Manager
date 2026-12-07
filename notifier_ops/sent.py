"""`notifications_sent` -- the ONE table the nightly notifier ever
writes (migration `0014_notifications_sent.sql`; LVTM-0006; 07 D9's own
enum, widened by 14 D7). Two functions only: check, then record.

⚠️ **`entity_id=0` is the entity-less sentinel**, not `NULL` -- see the
migration's own header comment for why `NULL` cannot dedupe correctly
here (SQLite's `UNIQUE` treats every `NULL` as distinct). Every
entity-less kind (`checkin`, `last_call`, `coaching_note`) MUST pass
`entity_id=0`; every other kind passes the real Habit/Allowance/Goal/Task
id it names. `0` can never collide with a genuine row id in this schema
(every entity table is `INTEGER PRIMARY KEY AUTOINCREMENT`, which starts
at 1 and never reuses a value).

The full `kind` vocabulary this phase writes, and what each guards:

| `kind`               | `entity_id`        | `period_start`            | Guards |
|----------------------|---------------------|---------------------------|--------|
| `checkin`            | `0` (none)          | the calendar date         | one Check-in per day |
| `last_call`          | `0` (none)          | the calendar date         | one Last Call per day |
| `reminder`           | the Task's item id  | the Task's due datetime   | one Reminder per Task |
| `countdown`          | the Goal's id       | the calendar date         | one Countdown per Goal per day (LVTM-0037) |
| `pace_allowance`     | the Allowance id    | the period's start date   | once per Allowance per period |
| `pace_goal`          | the Goal id         | the week's start date     | once per Goal per week |
| `coaching_note`      | `0` (none)          | the month's start date    | one note per month |
| `backfill_habit`     | the Habit id        | the closed period's date  | asked once, ever (14 D7) |
| `backfill_allowance` | the Allowance id    | the closed period's date  | asked once, ever (14 D7) |
| `review`             | the Goal id         | the review window's start | once per review cycle |
| `overdue_goal`       | the Goal id         | the Goal's `target_date`  | once per target date -- an Extend re-earns it |
| `reshape`            | the Goal id         | the lifecycle event's day | asked once per event (ticket 170) |

`period_start` is always an ISO date string -- an opaque, caller-defined
key this module has no opinion on beyond "a string", exactly like
`core.coaching_note.period_key`.
"""
from __future__ import annotations

import sqlite3

NO_ENTITY = 0


def was_sent(conn: sqlite3.Connection, kind: str, entity_id: int, period_start: str) -> bool:
    """Whether this exact `(kind, entity_id, period_start)` has already
    been sent -- the sole dedupe/rate-limit check the notifier ever
    makes. Pass `NO_ENTITY` (0) for an entity-less `kind`."""
    row = conn.execute(
        "SELECT 1 FROM notifications_sent WHERE kind = ? AND entity_id = ? AND period_start = ?",
        (kind, entity_id, period_start),
    ).fetchone()
    return row is not None


def record_sent(conn: sqlite3.Connection, kind: str, entity_id: int, period_start: str, sent_at: str) -> None:
    """Record that this push/line was actually sent -- the ONLY write
    the nightly job ever makes (LVTM-0006). `sent_at` is an explicit ISO
    timestamp, never the real wall clock, matching this project's
    established "no wall-clock calls outside bot.py" convention.

    Raises `sqlite3.IntegrityError` on a duplicate `(kind, entity_id,
    period_start)` rather than silently no-op'ing -- a caller that
    reaches this a second time for the same key has a bug in its own
    `was_sent` guard, and this table must not hide that."""
    conn.execute(
        "INSERT INTO notifications_sent (kind, entity_id, period_start, sent_at) "
        "VALUES (?, ?, ?, ?)",
        (kind, entity_id, period_start, sent_at),
    )
    conn.commit()
