"""Freezing a day from Telegram (ticket 85).

⚠️ **Proposed, never written inline**, exactly like `pause` — which is the
closest existing act and the right precedent. A freeze is a pause of every
Habit and Allowance for a day; if pausing *one* entity waits for a
confirming tap (04 D10), pausing thirty cannot reasonably skip it.

The blast radius argues the same way. A mis-heard voice note removes every
obligation for a whole day, and the failure is quiet: the page still
renders, the gauges still read, and the only symptom is that nothing is
owed — invisible until the day closes and no Forgone appears. One tap
against that is cheap.

⚠️ The prompt names the **date, the direction and the consequence** in
full, because a ✅ that only says "Freeze?" is the rubber stamp LVTM-0029
objects to.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from bot_ops.operations import FreezeOperation
from bot_ops.receipts import PendingConfirmation, Question, Receipt
from core.day_freeze import freeze_day, is_frozen, unfreeze_day
from core.sources import Source


def build_freeze_confirmation(
    conn: sqlite3.Connection, op: FreezeOperation, today: date
) -> PendingConfirmation | Question:
    """Propose the freeze, or explain why it cannot happen.

    ⚠️ Returns a **Question** rather than raising for a refusal. `bot.py`'s
    poller wraps `dispatch_update` in `except Exception`, so a raise
    reaches the user as complete silence — and silence after "freeze
    today" is indistinguishable from success, which is the worst possible
    answer for an act whose entire effect is invisible.
    """
    day = date.fromisoformat(op.day)

    if day < today:
        return Question(
            f"❓ {op.day} has already closed, so it can't be "
            f"{'frozen' if op.freeze else 'un-frozen'} — that would rewrite a day "
            "you've already been scored on. Only today or a future day can change.",
            op,
        )

    already = is_frozen(conn, day)
    if op.freeze and already:
        return Question(f"❓ {op.day} is already frozen.", op)
    if not op.freeze and not already:
        return Question(f"❓ {op.day} isn't frozen, so there's nothing to undo.", op)

    when = "Today" if day == today else op.day
    if op.freeze:
        reason = f"\nReason: {op.reason}" if op.reason else ""
        prompt = (
            f"🧊 Freeze {when} ({op.day})?{reason}\n"
            "Every daily Habit and Allowance stops being due for that day — no misses, "
            "no forgone XP, no broken streaks.\n"
            "⚠️ Weekly and monthly ones still count; pause one on its own if it needs the week off.\n"
            "⚠️ Tasks are NOT affected; anything due that day stays due.\n"
            "Anything you log anyway still counts and still earns."
        )
    else:
        prompt = (
            f"🔥 Un-freeze {when} ({op.day})?\n"
            "Every daily Habit and Allowance becomes due again for that day."
        )
    return PendingConfirmation(op, prompt, proposed_date=today)


def confirm_freeze(conn: sqlite3.Connection, op: FreezeOperation, today: date) -> Receipt:
    """Perform the freeze a ✅ was waiting on.

    ⚠️ `core.day_freeze` re-checks the past-day and already-frozen rules
    itself. That is not redundant: the proposal may have been built
    yesterday and tapped today, so the state it was built against can have
    moved underneath it."""
    day = date.fromisoformat(op.day)
    if op.freeze:
        freeze_day(conn, day, today, op.reason, source=Source.BOT)
        return Receipt(
            f"🧊 {op.day} is frozen. Nothing daily is due — log whatever you like, it still counts.",
            "day_freeze",
            0,
        )
    unfreeze_day(conn, day, today)
    return Receipt(f"🔥 {op.day} is no longer frozen. Everything is due again.", "day_freeze", 0)
