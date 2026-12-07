"""Pure scheduling decisions -- **windows, not instants** (CONTEXT.md
"Window"; LVTM-0015). Every function here is a plain predicate over an
explicit `now`/`conn`; the actual "run this every N seconds" plumbing
stays in `bot.py` itself, thin, exactly like phase 8's own long-poll
loop.

⚠️ **A window is a delivery range.** A call at 08:47 (inside the
Check-in window, having missed 08:00 exactly) still returns `True`; a
call at 14:00 (the window long closed) returns `False`, and the same
candidates are simply re-derived tomorrow -- nothing here ever looks for
"what did we miss" or replays anything (LVTM-0006: "a missed run is a
late nudge, never a wrong one").

⚠️ No wall-clock calls anywhere in this module -- `now` is explicit.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime

from core.countdown import countdown_goal
from notifier_ops.reminder import due_reminder_rows
from notifier_ops.sent import NO_ENTITY, was_sent

CHECK_IN_START = (8, 0)
CHECK_IN_END = (11, 0)
LAST_CALL_START = (21, 0)
LAST_CALL_END = (23, 0)
COUNTDOWN_START = (6, 0)
COUNTDOWN_END = (7, 0)


def _within_window(now: datetime, start: tuple[int, int], end: tuple[int, int]) -> bool:
    start_minutes = start[0] * 60 + start[1]
    end_minutes = end[0] * 60 + end[1]
    now_minutes = now.hour * 60 + now.minute
    return start_minutes <= now_minutes <= end_minutes


def due_check_in(conn: sqlite3.Connection, now: datetime) -> bool:
    """Inside the 08:00-11:00 window, and no `checkin` has been sent yet
    today. Does **not** check whether there is any content -- that is
    `notifier_ops.checkin.build_checkin`'s own job; a quiet day still
    returns `True` here and simply builds nothing."""
    if not _within_window(now, CHECK_IN_START, CHECK_IN_END):
        return False
    return not was_sent(conn, "checkin", NO_ENTITY, now.date().isoformat())


def due_last_call(conn: sqlite3.Connection, now: datetime) -> bool:
    """Inside the 21:00-23:00 window, and no `last_call` has been sent
    yet today."""
    if not _within_window(now, LAST_CALL_START, LAST_CALL_END):
        return False
    return not was_sent(conn, "last_call", NO_ENTITY, now.date().isoformat())


def due_countdown(conn: sqlite3.Connection, now: datetime) -> bool:
    """Inside the 06:00-07:00 window, a Goal is switched on to count down
    today, and no `countdown` has been sent for that Goal today
    (LVTM-0037). A missed window is skipped in silence; nothing replays."""
    if not _within_window(now, COUNTDOWN_START, COUNTDOWN_END):
        return False
    goal = countdown_goal(conn, now.date())
    return goal is not None and not was_sent(conn, "countdown", int(goal["id"]), now.date().isoformat())


def due_reminders(conn: sqlite3.Connection, now: datetime) -> list[int]:
    """Every Task id whose Reminder is due right now and not yet sent --
    the only push kind with no window to be inside of (CONTEXT.md
    "Reminder": "any time -- you chose it")."""
    return [int(row["id"]) for row, _due_dt in due_reminder_rows(conn, now)]
