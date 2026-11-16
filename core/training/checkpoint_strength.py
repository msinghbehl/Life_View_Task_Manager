"""A strength Checkpoint's month, read from the Gain fold (ticket 147b D4;
LVTM-0038 as amended; LVTM-0039).

```
in scope   every exercise on a live, active Program's live Slots (147a D6)
due(d)     max(gain_due_on(E, d), window start + 14 days): 147a's 2-week rule,
           with every lift given a fair 2 weeks from the window's start
missed(d)  d > due(d)
verdict    missed  as soon as any in-scope exercise is missed on a day of the
                   window (a miss cannot be undone by a later Gain)
           met     once due_on has passed with no such day
           in_progress otherwise
```

Nothing is stored. `gain_due_on` is 147a's own rule, read per day: it only
moves on a day the exercise was logged, so it is read once at the window's
start and once per logged day inside it, and is constant in between.

⚠️ The floor is what keeps a month judging only its own days: a lift already
overdue when the window opens is not a miss on day one, only if it still has
no Gain 2 weeks in (decided 2026-11-15). A lift first logged inside the
window is already due 2 weeks after that log, so it needs nothing extra.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.training.gain import GAIN_DUE_DAYS, gain_due_on, program_gains

_DAY = timedelta(days=1)


def window_due_on(conn: sqlite3.Connection, exercise_id: int, start: date, day: date) -> date | None:
    """147a's `gain_due_on` as of `day`, never before `start` + 14 days."""
    due = gain_due_on(conn, exercise_id, day)
    return None if due is None else max(due, start + timedelta(days=GAIN_DUE_DAYS))


def _logged_days(conn: sqlite3.Connection, exercise_id: int, start: date, end: date) -> list[date]:
    rows = conn.execute(
        "SELECT DISTINCT s.occurred_on FROM session s "
        "JOIN prescribed_set ps ON ps.session_id = s.id "
        "JOIN logged_set ls ON ls.prescribed_set_id = ps.id "
        "WHERE ps.exercise_id = ? AND ls.voided_at IS NULL AND s.deleted_at IS NULL "
        "AND s.occurred_on > ? AND s.occurred_on <= ? ORDER BY s.occurred_on",
        (exercise_id, start.isoformat(), end.isoformat()),
    ).fetchall()
    return [date.fromisoformat(r[0]) for r in rows]


def missed_on(conn: sqlite3.Connection, exercise_id: int, start: date, end: date) -> list[date]:
    """The first day of each run of missed days in `[start, end]`."""
    if end < start:
        return []
    events = [start, *_logged_days(conn, exercise_id, start, end)]
    runs: list[date] = []
    missed_through: date | None = None
    for i, day in enumerate(events):
        last = events[i + 1] - _DAY if i + 1 < len(events) else end
        due = window_due_on(conn, exercise_id, start, day)
        if due is None or due >= last:
            continue
        first = max(day, due + _DAY)
        if missed_through != first - _DAY:
            runs.append(first)
        missed_through = last
    return runs


def in_scope_exercises(conn: sqlite3.Connection, as_of: date) -> list[dict]:
    """147a's per-exercise read for every live, active Program, one row per exercise."""
    exercises: dict[int, dict] = {}
    for program in conn.execute("SELECT id FROM program_live WHERE active = 1 ORDER BY id"):
        for item in program_gains(conn, program["id"], as_of):
            exercises.setdefault(item["exercise_id"], item)
    return list(exercises.values())


def strength_window(conn: sqlite3.Connection, start: date, due_on: date, today: date) -> dict:
    """The verdict over `[start, due_on]` as of `today`, and per exercise its
    last Gain, 147a's `gain_due_on`, this window's due date and whether it has
    passed, next-Gain numbers and missed-on dates. A month that has not begun
    has nothing to read yet."""
    if today < start:
        return {"verdict": "in_progress", "exercises": []}
    as_of = min(today, due_on)
    exercises = []
    for item in in_scope_exercises(conn, as_of):
        due = window_due_on(conn, item["exercise_id"], start, as_of)
        exercises.append({
            **item,
            "window_due_on": due.isoformat() if due else None,
            "window_missed": due is not None and as_of > due,
            "missed_on": [d.isoformat() for d in missed_on(conn, item["exercise_id"], start, as_of)],
        })
    if any(e["missed_on"] for e in exercises):
        verdict = "missed"
    else:
        verdict = "met" if today > due_on else "in_progress"
    return {"verdict": verdict, "exercises": exercises}
