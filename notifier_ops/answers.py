"""Answering a Check-in / Last Call button (ticket 99).

⚠️ **These buttons were never wired.** `notifier_ops.messages`'
`question_keyboard` built a "stable, parseable convention a future
inbound-callback dispatcher can route on ... but not the live Telegram
inbound wiring itself", and that dispatcher was never written. `bot.py`
understood exactly one callback vocabulary -- `confirm:<uuid>` /
`cancel:<uuid>`, backed by the in-memory `_PENDING` dict -- so EVERY
notifier button fell through to its `_PENDING.pop` miss and answered
**"This confirmation has expired."**

Nothing had expired. The message was the most misleading one available:
it blamed timing for something that could never have worked at any speed,
and it taught the user their taps were too slow.

⚠️ **This module stays pure.** It takes a parsed answer and returns the
text to send, writing through the ordinary `core` primitives and nothing
else -- no Telegram objects, no network. `bot.py` owns the transport, as
it does for every other reply, which is also what keeps `bot.py` from
growing a second copy of these rules.

⚠️ **A refusal must be words, never a raise.** `bot.py`'s poller wraps
`_dispatch_update` in `except Exception`, so a raise here reaches the
user as complete silence -- indistinguishable from the bug being fixed.
Every failure path below returns a sentence.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date

from core.allowance_log import remaining as allowance_remaining
from core.allowances import get_allowance_or_raise
from core.entries import create_entry
from core.habit_log import current_streak, log_completion
from core.habits import get_live_habit_or_raise
from core.sources import Source
from core.units import Unit


@dataclass(frozen=True)
class CheckinAnswer:
    """One parsed `checkin:` callback."""

    kind: str
    entity_table: str
    entity_id: int
    period_start: date
    argument: str


def parse_checkin_callback(data: str) -> CheckinAnswer | None:
    """`checkin:<kind>:<table>:<id>:<period_start>:<arg>` -> parsed, or
    `None` if this is not a checkin callback at all.

    Returns `None` rather than raising for a malformed payload: a button
    from an older build of the bot is a real possibility (Telegram keeps
    old messages clickable forever), and the caller turns `None` into a
    sentence rather than a crash."""
    parts = data.split(":")
    if len(parts) != 6 or parts[0] != "checkin":
        return None
    _, kind, entity_table, raw_id, raw_period, argument = parts
    try:
        return CheckinAnswer(
            kind=kind,
            entity_table=entity_table,
            entity_id=int(raw_id),
            period_start=date.fromisoformat(raw_period),
            argument=argument,
        )
    except ValueError:
        return None


def answer_checkin(conn: sqlite3.Connection, answer: CheckinAnswer, today: date) -> str:
    """Apply one tapped answer and return the reply text."""
    handler = _HANDLERS.get(answer.kind)
    if handler is None:
        return f"⚠️ I don't know how to answer a {answer.kind!r} question yet."
    try:
        return handler(conn, answer, today)
    except ValueError as exc:
        # `core`'s refusal channel. Its messages are written to be read.
        return f"⚠️ {exc}"


def _last_call_habit(conn: sqlite3.Connection, answer: CheckinAnswer, today: date) -> str:
    habit = get_live_habit_or_raise(conn, answer.entity_id)
    if answer.argument == "skip":
        # ⚠️ Deliberately writes NOTHING -- not even a pause. "Skip
        # tonight" tapped at 9pm, once you already know the day is lost,
        # is exactly the save-from-slip-up act ticket 98 was designed to
        # prevent; turning it into a freeze would hand back through this
        # button the thing that ticket refused to give. The day closes
        # honestly.
        return f'👍 Left "{habit["name"]}" alone — tonight closes as it stands.'
    log_completion(conn, answer.entity_id, answer.period_start, today, source=Source.BOT)
    streak = current_streak(conn, answer.entity_id, today)
    return f'✅ {habit["name"]} done — streak {streak}'


def _last_call_allowance(conn: sqlite3.Connection, answer: CheckinAnswer, today: date) -> str:
    allowance = get_allowance_or_raise(conn, answer.entity_id)
    name = allowance["name"]
    if answer.argument == "skip":
        return f'👍 Left "{name}" alone — tonight closes as it stands.'

    # ⚠️ "Done now" on a Floor means "I reached it", so the Entry is
    # exactly what is still outstanding. Writing a bare 1 would claim the
    # button did something it visibly did not, and writing the full bound
    # would double-count everything already logged today.
    outstanding = allowance_remaining(conn, answer.entity_id, answer.period_start)
    if outstanding <= 0:
        return f'👍 "{name}" had already reached its Floor — nothing to add.'
    unit = Unit(allowance["unit"])
    create_entry(
        conn, outstanding, unit, answer.period_start, (answer.entity_id,), today,
        note="Last Call", source=Source.BOT,
    )
    return f'✅ {name} — logged {unit.format(outstanding)} to reach the Floor.'


def _needs_more_than_a_tap(conn: sqlite3.Connection, answer: CheckinAnswer, today: date) -> str:
    """⚠️ `review` and `overdue_goal` carry answers that need a DATE, and
    a date cannot ride a button. LVTM-0009 is explicit that a multi-turn
    chat flow to set a value belongs in a form instead -- so this says so
    plainly and names the surface, rather than opening an interrogation
    or, worse, writing a guessed date.

    This is still strictly better than what shipped: the button now tells
    the truth instead of claiming to have expired."""
    where = {
        "review": "the Goal's Review on the web UI",
        "overdue_goal": "the Goal page on the web UI",
    }[answer.kind]
    return (
        f'📝 "{answer.argument}" needs a date, which a button can\'t carry — '
        f"set it in {where}. (Noted, nothing was written.)"
    )


def _backfill(conn: sqlite3.Connection, answer: CheckinAnswer, today: date) -> str:
    if answer.argument == "no":
        return "👍 Noted — nothing logged, that period stays as it closed."
    if answer.entity_table == "habit":
        habit = get_live_habit_or_raise(conn, answer.entity_id)
        # ⚠️ Written against the period the QUESTION named, never
        # `today`. That is the whole point of carrying `period_start` in
        # the payload — a Backfill that landed on today would silently
        # log the wrong day and move the wrong verdict.
        log_completion(conn, answer.entity_id, answer.period_start, today, source=Source.BOT)
        return (
            f'✅ {habit["name"]} backfilled for {answer.period_start.isoformat()} — '
            f"streak {current_streak(conn, answer.entity_id, today)}"
        )
    allowance = get_allowance_or_raise(conn, answer.entity_id)
    unit = Unit(allowance["unit"])
    # ⚠️ An Allowance Backfill needs an AMOUNT, and "yes" is not one.
    # Guessing the outstanding figure here would assert a number the user
    # never gave — for a Cap that is the difference between met and
    # breached, so it must be asked for, not inferred.
    return (
        f'📝 How much for "{allowance["name"]}" on '
        f"{answer.period_start.isoformat()}? Reply with the amount in "
        f"{unit.value.lower()} and I'll log it against that day."
    )


_HANDLERS = {
    "last_call_habit": _last_call_habit,
    "last_call_allowance": _last_call_allowance,
    "backfill_habit": _backfill,
    "backfill_allowance": _backfill,
    "review": _needs_more_than_a_tap,
    "overdue_goal": _needs_more_than_a_tap,
}
