"""A Goal's Checkpoints, folded as of a day (ticket 147b D4; LVTM-0006,
LVTM-0038 as amended). Nothing here is stored.

```
window      the first Checkpoint of a kind opens at the Goal's first live
            Reading (the plan's weigh-in); each later one at the previous
            one's due_on (weight: the line starts there) or the day after
            it (strength: the days that belong to this month)
weight      in_progress until due_on has passed; then met iff the latest
            live Reading on or before due_on is at or past the target in the
            Goal's direction, else missed. A Reading after due_on never counts
            expected_today = the straight line from the window's starting
            target (the previous target, or start_value) to this target
            behind_by = how far the current Reading is worse than expected
strength    core.training.checkpoint_strength
current     the first due_on that has not passed
```

Colours and copy belong to the web (147c/147d read the same figures).
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from fractions import Fraction

from core.goal_checkpoints import live_checkpoints
from core.goal_readings import current_value
from core.goals import get_goal_or_raise
from core.training.checkpoint_strength import strength_window


def _first_reading_on(conn: sqlite3.Connection, goal_id: int) -> date | None:
    row = conn.execute(
        "SELECT MIN(occurred_on) FROM goal_reading_live WHERE goal_id = ?", (goal_id,)
    ).fetchone()
    return date.fromisoformat(row[0]) if row[0] else None


def _closing_reading(conn: sqlite3.Connection, goal_id: int, due_on: date) -> int | None:
    row = conn.execute(
        "SELECT amount FROM goal_reading_live WHERE goal_id = ? AND occurred_on <= ? "
        "ORDER BY occurred_on DESC, id DESC LIMIT 1",
        (goal_id, due_on.isoformat()),
    ).fetchone()
    return int(row["amount"]) if row is not None else None


def straight_line(start: date, from_value: int, due_on: date, to_value: int, today: date) -> int:
    """The value on the straight line from `from_value` at `start` to
    `to_value` at `due_on`, read on `today` clamped into that window."""
    if due_on <= start:
        return to_value
    elapsed = (min(max(today, start), due_on) - start).days
    return round(from_value + Fraction((to_value - from_value) * elapsed, (due_on - start).days))


def _weight(
    conn: sqlite3.Connection, goal: sqlite3.Row, row: sqlite3.Row, start: date, from_value: int,
    today: date,
) -> dict:
    due_on = date.fromisoformat(row["due_on"])
    target = int(row["target_value"])
    descending = int(goal["target_value"]) < int(goal["start_value"])
    closing = _closing_reading(conn, goal["id"], due_on)
    if today <= due_on:
        verdict = "in_progress"
    elif closing is not None and (closing <= target if descending else closing >= target):
        verdict = "met"
    else:
        verdict = "missed"
    current = current_value(conn, goal["id"])
    expected = straight_line(start, from_value, due_on, target, today)
    return {
        "target_value": target,
        "start_target": from_value,
        "current_value": current,
        "closing_value": closing,
        "expected_today": expected,
        "behind_by": current - expected if descending else expected - current,
        "verdict": verdict,
    }


def checkpoint_folds(conn: sqlite3.Connection, goal_id: int, today: date) -> dict:
    goal = get_goal_or_raise(conn, goal_id)
    rows = live_checkpoints(conn, goal_id)
    if not rows:
        return {"goal_id": goal_id, "today": today.isoformat(), "current_due_on": None, "checkpoints": []}
    opened = _first_reading_on(conn, goal_id) or date.fromisoformat(rows[0]["created_at"][:10])
    previous: dict[str, date | None] = {"weight": None, "strength": None}
    previous_target = goal["start_value"]
    current_due_on = next((r["due_on"] for r in rows if today <= date.fromisoformat(r["due_on"])), None)
    out = []
    for row in rows:
        due_on = date.fromisoformat(row["due_on"])
        last = previous[row["kind"]]
        if row["kind"] == "weight":
            start = last or opened
            fold = _weight(conn, goal, row, start, int(previous_target), today)
            previous_target = row["target_value"]
        else:
            start = last + timedelta(days=1) if last else opened
            fold = strength_window(conn, start, due_on, today)
        previous[row["kind"]] = due_on
        out.append({
            "id": row["id"],
            "kind": row["kind"],
            "due_on": row["due_on"],
            "window_start": start.isoformat(),
            "current": row["due_on"] == current_due_on,
            "editable": row["kind"] == "weight" and today <= due_on,
            **fold,
        })
    return {"goal_id": goal_id, "today": today.isoformat(), "current_due_on": current_due_on, "checkpoints": out}
