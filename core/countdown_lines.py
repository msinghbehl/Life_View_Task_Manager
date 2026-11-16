"""The Countdown's lines (ticket 147c D3), each read from a fold that already
exists. Plain data: no colour, no copy.

```
gym week   per linked Habit: done and required in its current period, days
           left in it (today included), slack = days_left - (required - done)
gains due  every in-scope lift that is missed, or due on or before the end
           of the linked gym Habit's current period; soonest first, uncut
eating     per linked Allowance: yesterday's closed verdict and today's gauge
```

"The gym Habit" is the linked Habit a live, active Program points at: the
one whose period the lifts are trained in. A Goal no gym Habit serves has no
Gains due at all.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.allowance_log import check_breach, current_bound, period_outcomes_for, remaining
from core.allowances import Direction, get_allowance_or_raise
from core.habit_streak import current_period, current_period_progress, is_paused_on
from core.period_outcomes import RawOutcome
from core.training.checkpoint_strength import in_scope_exercises


def gym_week(conn: sqlite3.Connection, habit_id: int, today: date) -> dict:
    """`required == 0` is nothing due (LVTM-0022), so it has no slack to read."""
    cadence, done, required = current_period_progress(conn, habit_id, today)
    period = current_period(conn, habit_id, today)
    line: dict = {
        "habit_id": habit_id, "cadence": cadence, "done": done, "required": required,
        "paused": is_paused_on(conn, habit_id, today),
        "period_end": None, "days_left": None, "slack": None,
    }
    if period is None or required == 0:
        return line
    days_left = (period.end - today).days + 1
    return {**line, "period_end": period.end.isoformat(), "days_left": days_left,
            "slack": days_left - (required - done)}


def gym_habit_id(conn: sqlite3.Connection, habit_ids: list[int]) -> int | None:
    trained = {
        r[0] for r in conn.execute("SELECT habit_id FROM program_live WHERE active = 1 AND habit_id IS NOT NULL")
    }
    return next((h for h in habit_ids if h in trained), None)


def _lift(item: dict, *, windowed: bool) -> dict:
    due = item["window_due_on"] if windowed else item["gain_due_on"]
    return {
        "exercise_id": item["exercise_id"], "name": item["name"], "kind": item["kind"],
        "bar": item["bar"], "next_gain": item["next_gain"], "due_on": due,
        "missed": item["window_missed"] if windowed else item["missed"],
    }


def gains_due(conn: sqlite3.Connection, through: date, strength: dict | None, today: date) -> dict:
    """With a current strength Checkpoint its window due dates rule (147b);
    else 147a's own. The horizon is a period end, never a tuned day count."""
    items = strength["exercises"] if strength is not None else in_scope_exercises(conn, today)
    lifts = [_lift(item, windowed=strength is not None) for item in items]
    listed = [
        lift for lift in lifts
        if lift["missed"] or (lift["due_on"] is not None and date.fromisoformat(lift["due_on"]) <= through)
    ]
    listed.sort(key=lambda lift: (lift["due_on"] or "", lift["exercise_id"]))
    return {"through": through.isoformat(), "lifts": listed}


_FAILED = {Direction.CAP: "breach", Direction.FLOOR: "short"}
_VERDICT = {RawOutcome.MET: "met", RawOutcome.PAUSED: "paused"}


def yesterday_verdict(conn: sqlite3.Connection, allowance_id: int, today: date) -> str | None:
    """The verdict of the period that closed yesterday, or `None` when none
    did (a week or month still running). Read as the one outcome the fold
    gains between yesterday and today, so it is exactly the fold's verdict."""
    closed = period_outcomes_for(conn, allowance_id, today)
    before = period_outcomes_for(conn, allowance_id, today - timedelta(days=1))
    if len(closed) == len(before):
        return None
    outcome = closed[-1]
    if outcome is RawOutcome.FAILED:
        return _FAILED[Direction(get_allowance_or_raise(conn, allowance_id)["direction"])]
    return _VERDICT[outcome]


def eating_line(conn: sqlite3.Connection, allowance: sqlite3.Row, today: date) -> dict:
    allowance_id = allowance["id"]
    return {
        "allowance_id": allowance_id,
        "direction": allowance["direction"],
        "period": allowance["period"],
        "unit": allowance["unit"],
        "yesterday": yesterday_verdict(conn, allowance_id, today),
        "remaining": remaining(conn, allowance_id, today),
        "bound": current_bound(conn, allowance_id, today),
        "breached": check_breach(conn, allowance_id, today),
    }
