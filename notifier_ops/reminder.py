"""`build_reminders` -- the only push permitted to break the two
scheduled windows (CONTEXT.md "Reminder"; migration
`0015_item_reminder_fields.sql`).

⚠️ **Every read/write of `item.due_time`/`item.reminder_lead_minutes`
goes through plain SQL in this module, never through `core.items`.**
That file is a phase-2 file this phase may not modify, and the two
columns it would need a new function for do not exist in any function
signature there. Reading/writing them via direct SQL mirrors an already
-established pattern in this codebase (`bot.py`'s own `_handle_remaining`
queries `allowance_live` directly with no `core.allowances` wrapper) --
it is not a new convention, just this module's own narrow slice of it.

⚠️ **`[Done]` calls `core.items.complete_task` directly** -- that is an
ordinary import of an existing *public* function, not an edit to
`core/items.py`.

⚠️ **`[Snooze]`'s exact mechanism, chosen and documented rather than
inventing a new stored flag.** Snoozing moves the Task's own
`due_time`/`due_date` forward by `SNOOZE_MINUTES`, which is a write to
columns this very phase's migration created for this very purpose --
not a new table, not a new "state" column. The next `build_reminders`
scan computes a fresh `fire_at`/dedupe key purely from the Task's
(now-later) `due_date`/`due_time`, with nothing else to remember. No
`notifications_sent` row is needed to represent "snoozed until X" --
the Task's own due fields already are that value.

Dedupe key: `(kind="reminder", entity_id=item_id, period_start=<the
Task's due-datetime this reminder was computed from, ISO>)` -- moving
`due_time` for a Snooze produces a **new** due-datetime and therefore a
brand-new key, so the old key staying "sent" forever is correct: that
exact instant's reminder really was sent, once.

⚠️ **No upper cutoff on lateness.** Unlike Check-in/Last Call, a
Reminder has no closing window (CONTEXT.md: "any time -- you chose it")
-- a run that first notices a Task's `fire_at` has already passed still
sends it, once, deduped as always. This is the one push kind LVTM-0015
explicitly exempts from the two scheduled windows.

⚠️ No wall-clock calls anywhere in this module -- `now` is explicit.
"""
from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta

from core.items import complete_task
from notifier_ops.messages import PushKind, ReminderPush, done_snooze_keyboard
from notifier_ops.sent import record_sent, was_sent

DEFAULT_LEAD_MINUTES = 30
SNOOZE_MINUTES = 10
REMINDER_KIND = "reminder"


def _due_datetime(row: sqlite3.Row) -> datetime | None:
    """`None` for a dated-but-timeless Task -- CONTEXT.md's own "a dated
    Task with no time gets nothing".

    ⚠️ Deliberately **naive** (no `tzinfo`), matching every `now` this
    module and `notifier_ops.schedule`/`notifier_ops.nightly` are called
    with -- unlike `core.periods`'s Pacific-aware period-boundary
    arithmetic (needed there for DST-safe *day* boundaries), a Reminder
    only ever compares minute-of-day wall-clock instants within the same
    single-user, single-timezone deployment (LVTM-0005: one VPS), so a
    consistent naive clock throughout this module needs no DST handling
    to stay correct."""
    if row["due_date"] is None or row["due_time"] is None:
        return None
    d = date.fromisoformat(row["due_date"])
    hour, minute = (int(part) for part in str(row["due_time"]).split(":"))
    return datetime(d.year, d.month, d.day, hour, minute)  # noqa: DTZ001


def _lead_minutes(row: sqlite3.Row) -> int:
    return int(row["reminder_lead_minutes"]) if row["reminder_lead_minutes"] is not None else DEFAULT_LEAD_MINUTES


def due_reminder_rows(conn: sqlite3.Connection, now: datetime) -> list[tuple[sqlite3.Row, datetime]]:
    """Every still-`Open` Task with a due date **and** time whose
    `fire_at` (`due - lead`) has arrived and has not yet been sent --
    `(row, due_datetime)` pairs, oldest due first."""
    rows = conn.execute(
        "SELECT * FROM item_live WHERE kind = 'Task' AND status = 'Open' "
        "AND due_date IS NOT NULL AND due_time IS NOT NULL ORDER BY due_date, due_time, id"
    ).fetchall()

    due: list[tuple[sqlite3.Row, datetime]] = []
    for row in rows:
        due_dt = _due_datetime(row)
        if due_dt is None:
            continue
        fire_at = due_dt - timedelta(minutes=_lead_minutes(row))
        if now < fire_at:
            continue
        if was_sent(conn, REMINDER_KIND, int(row["id"]), due_dt.isoformat()):
            continue
        due.append((row, due_dt))
    return due


def build_reminders(conn: sqlite3.Connection, now: datetime) -> list[ReminderPush]:
    """Builds and records every due Reminder in one pass -- see
    `notifier_ops.checkin`'s own note on why this package commits its
    dedupe rows at build/decision time rather than waiting on a
    confirmed external send."""
    pushes = []
    for row, due_dt in due_reminder_rows(conn, now):
        item_id = int(row["id"])
        text = f'⏰ "{row["body"]}" is due at {due_dt.strftime("%H:%M")}.'
        pushes.append(
            ReminderPush(
                kind=PushKind.REMINDER,
                text=text,
                keyboard=done_snooze_keyboard(item_id),
                item_id=item_id,
            )
        )
        record_sent(conn, REMINDER_KIND, item_id, due_dt.isoformat(), now.isoformat())
    return pushes


def handle_done(conn: sqlite3.Connection, item_id: int, today: date) -> None:
    """`[Done]` -- marks the Task complete via the existing public
    `core.items.complete_task`, unchanged."""
    complete_task(conn, item_id, completed_on=today)


def handle_snooze(conn: sqlite3.Connection, item_id: int, now: datetime) -> None:
    """`[Snooze]` -- pushes the Task's own `due_date`/`due_time` forward
    by `SNOOZE_MINUTES`, so the next `build_reminders` scan computes a
    fresh `fire_at` with no separate stored "snoozed" flag (see this
    module's own docstring).

    ⚠️ **LVTM-0024**: `due_date` goes through `core.task_due_dates
    .establish_or_supersede_due_date`, never a raw `UPDATE`, even though
    a snooze almost always keeps the same calendar day -- the rare
    midnight-crossing snooze (fired at 23:5x) genuinely does change
    `due_date`, and this is a Task's due date the same way a hand-edit
    is: a plain overwrite would erase an already-CLOSED day's Forgone/
    Mark exactly like the bug LVTM-0024 fixes. `due_time` is unaffected
    by that fix -- it gates nothing LVTM-0024's `mark(day)` test reads --
    and stays a plain column, written directly and folded into the same
    commit `establish_or_supersede_due_date` issues."""
    from core.task_due_dates import establish_or_supersede_due_date

    row = conn.execute("SELECT * FROM item WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        raise ValueError(f"Item id={item_id} does not exist")
    current_due = _due_datetime(row)
    base = max(now, current_due) if current_due is not None else now
    new_due = base + timedelta(minutes=SNOOZE_MINUTES)
    conn.execute(
        "UPDATE item SET due_time = ? WHERE id = ?",
        (new_due.strftime("%H:%M"), item_id),
    )
    establish_or_supersede_due_date(conn, item_id, new_due.date().isoformat(), now.date())
