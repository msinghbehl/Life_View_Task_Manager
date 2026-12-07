"""The Countdown (ticket 147c D2-D4; CONTEXT.md "Countdown"; LVTM-0037): which
Goal counts down, what it says, and its level. Folded on every read
(LVTM-0006); Today's block and 147d's push read this one fold.

```
goal       the soonest-target_date live Goal switched on, Dated, neither
           Achieved nor Missed, target_date >= today (ties: lower id). An
           Overdue Goal is never chosen: the Overdue machinery speaks for it
days_left  to the current Checkpoint's due_on, else the Goal's target_date
weight     the current weight Checkpoint's line (147b), else the Goal's own
           start -> target line, for a Measured Goal; absent otherwise.
           `current_value` is the weekly average (LVTM-0041) and the line is
           read at the Sunday closing that week, not today
level      missed   a linked Habit's period can no longer be met (slack < 0),
                    a listed lift is missed, or the current strength
                    Checkpoint is already missed
           at_risk  behind_by > 0, slack == 0, or any lift listed
           on_pace  otherwise. Eating never moves it (147 decision 12)
```

⚠️ A paused period folds PAUSED, never FAILED (LVTM-0024), so a paused
Habit's slack can neither miss nor risk the Countdown.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.allowances import has_started_by
from core.countdown_lines import eating_line, gains_due, gym_habit_id, gym_week
from core.goal_checkpoint_folds import checkpoint_folds, straight_line
from core.goal_weekly import weekly_reading


def countdown_goal(conn: sqlite3.Connection, today: date) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM goal_live WHERE countdown = 1 AND kind = 'dated' "
        "AND achieved_at IS NULL AND missed_at IS NULL AND target_date >= ? "
        "ORDER BY target_date, id LIMIT 1",
        (today.isoformat(),),
    ).fetchone()


def _linked(conn: sqlite3.Connection, goal_id: int, table: str, kind: str) -> list[sqlite3.Row]:
    return conn.execute(
        f"SELECT t.* FROM {table} t JOIN goal_link_live l ON l.entity_id = t.id "
        "WHERE l.goal_id = ? AND l.entity_kind = ? AND t.deleted_at IS NULL ORDER BY t.id",
        (goal_id, kind),
    ).fetchall()


def _goal_line(conn: sqlite3.Connection, goal: sqlite3.Row, today: date) -> dict | None:
    """The Goal's own start -> target, from the day its start was stated (its
    creation, or an earlier first Reading) to its target_date."""
    if goal["measure_kind"] is None:
        return None
    first = conn.execute(
        "SELECT MIN(occurred_on) FROM goal_reading_live WHERE goal_id = ?", (goal["id"],)
    ).fetchone()[0]
    start = min(filter(None, (goal["created_at"][:10], first)))
    start_value, target = int(goal["start_value"]), int(goal["target_value"])
    now = weekly_reading(conn, goal["id"], on=today)
    current = now.value
    expected = straight_line(
        date.fromisoformat(start), start_value, date.fromisoformat(goal["target_date"]), target,
        now.anchor_day or today,
    )
    return {
        "from_value": start_value, "target_value": target, "current_value": current,
        "current_week_start": None if now.week_start is None else now.week_start.isoformat(),
        "current_source": now.source,
        "expected_today": expected,
        "behind_by": current - expected if target < start_value else expected - current,
    }


def _weight(conn: sqlite3.Connection, goal: sqlite3.Row, checkpoint: dict | None, today: date) -> dict | None:
    if checkpoint is None:
        line = _goal_line(conn, goal, today)
    else:
        line = {"from_value": checkpoint["start_target"], **{key: checkpoint[key] for key in (
            "target_value", "current_value", "expected_today", "behind_by",
            "current_week_start", "current_source",
        )}}
    return None if line is None else {**line, "unit": goal["unit"]}


def countdown_state(conn: sqlite3.Connection, today: date) -> dict | None:
    """Plain data, no colour or copy. `habit_ids`/`allowance_ids` are exactly
    the rows the block shows, so Today absorbs those and nothing else."""
    goal = countdown_goal(conn, today)
    if goal is None:
        return None
    folds = checkpoint_folds(conn, goal["id"], today)
    current = {c["kind"]: c for c in folds["checkpoints"] if c["current"]}
    due_on = folds["current_due_on"] or goal["target_date"]
    habit_ids = [h["id"] for h in _linked(conn, goal["id"], "habit", "habit")]
    allowances = [
        a for a in _linked(conn, goal["id"], "allowance", "allowance")
        if (a["archived_from"] is None or a["archived_from"] > today.isoformat())
        and has_started_by(conn, a["id"], today)
    ]
    weeks = [gym_week(conn, habit_id, today) for habit_id in habit_ids]
    gym = gym_habit_id(conn, habit_ids)
    gym_end = next((w["period_end"] for w in weeks if w["habit_id"] == gym), None)
    strength = current.get("strength")
    return {
        "today": today.isoformat(),
        "goal": {
            "id": goal["id"], "name": goal["name"], "area_id": goal["area_id"],
            "target_date": goal["target_date"],
        },
        "checkpoint": None if not current else {
            "due_on": due_on,
            "weight_target": current["weight"]["target_value"] if "weight" in current else None,
            "strength_verdict": strength["verdict"] if strength else None,
        },
        "days_left": (date.fromisoformat(due_on) - today).days,
        "weight": _weight(conn, goal, current.get("weight"), today),
        "habits": weeks,
        "gains_due": None if gym is None else gains_due(
            conn, date.fromisoformat(gym_end) if gym_end else today, strength, today
        ),
        "eating": [eating_line(conn, a, today) for a in allowances],
        "habit_ids": habit_ids,
        "allowance_ids": [a["id"] for a in allowances],
    }


def countdown_level(state: dict) -> str:
    """`'on_pace' | 'at_risk' | 'missed'`, read from the state alone."""
    slacks = [h["slack"] for h in state["habits"] if h["slack"] is not None and not h["paused"]]
    lifts = state["gains_due"]["lifts"] if state["gains_due"] else []
    checkpoint = state["checkpoint"] or {}
    if (
        any(slack < 0 for slack in slacks)
        or any(lift["missed"] for lift in lifts)
        or checkpoint.get("strength_verdict") == "missed"
    ):
        return "missed"
    weight = state["weight"]
    # No spare day is a risk only in a multi-day period: a daily Habit not yet
    # done today has slack 0 every morning, and that is today's task.
    no_spare_day = any(
        h["slack"] == 0 and h.get("cadence") != "day" and not h["paused"]
        for h in state["habits"]
        if h["slack"] is not None
    )
    if (weight is not None and weight["behind_by"] > 0) or no_spare_day or lifts:
        return "at_risk"
    return "on_pace"
