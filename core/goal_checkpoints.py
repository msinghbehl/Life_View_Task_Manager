"""The `goal_checkpoint` rows: writing, listing and editing them (ticket
147b D2/D6; CONTEXT.md "Checkpoint"; LVTM-0038 as amended).

A Checkpoint is a dated target owned by one live Dated Goal. A `weight` one
carries a target on its Goal's own Reading log; a `strength` one carries
none and reads the Gain fold. Their verdicts are folds
(`core.goal_checkpoint_folds`), never stored.

⚠️ Nothing in the Goal machinery reads this table: no Readings, no Overdue,
no Extend, no Review. `tests/test_147b_checkpoints.py` proves the Overdue
scan and the classifier's Measured-Goal list never return a Checkpoint.

⚠️ No wall-clock calls: `today` is a parameter.
"""
from __future__ import annotations

import calendar
import sqlite3
from datetime import date

from core.goals import GoalKind, get_live_goal_or_raise

KINDS = ("weight", "strength")


def month_ends(today: date, target_date: date) -> list[date]:
    """Each month end from `today`'s month through `target_date`, the last one
    moved onto `target_date` itself. Dec 1 to Apr 30 is five dates."""
    if target_date < today:
        raise ValueError(f"target_date {target_date.isoformat()} is in the past")
    ends: list[date] = []
    year, month = today.year, today.month
    while True:
        end = date(year, month, calendar.monthrange(year, month)[1])
        if end >= target_date:
            return [*ends, target_date]
        ends.append(end)
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_weight_targets(start_value: int, target_value: int, targets: list[int]) -> None:
    """Each target lies between start and target and moves toward the target
    month on month (flat allowed), and the last one is the Goal's target."""
    if not targets or not all(_is_int(t) for t in targets):
        raise ValueError("weight targets must be a non-empty list of integers")
    if targets[-1] != target_value:
        raise ValueError("the last weight target must equal the Goal's target_value")
    sign = 1 if target_value > start_value else -1
    previous = start_value
    for t in targets:
        if (t - previous) * sign < 0:
            raise ValueError(
                "weight targets must move from start_value toward target_value, month on month"
            )
        previous = t


def insert_checkpoint_without_commit(
    conn: sqlite3.Connection, goal_id: int, kind: str, due_on: date, target_value: int | None
) -> int:
    goal = get_live_goal_or_raise(conn, goal_id)
    if GoalKind(goal["kind"]) is not GoalKind.DATED:
        raise ValueError(f"goal {goal_id} is not Dated -- only a Dated Goal has Checkpoints")
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}, got {kind!r}")
    if kind == "weight" and goal["measure_kind"] is None:
        raise ValueError(f"goal {goal_id} has no measure -- a weight Checkpoint targets its Readings")
    if due_on > date.fromisoformat(goal["target_date"]):
        raise ValueError(f"a Checkpoint due {due_on.isoformat()} falls after its Goal's target_date")
    cursor = conn.execute(
        "INSERT INTO goal_checkpoint (goal_id, kind, due_on, target_value) VALUES (?, ?, ?, ?)",
        (goal_id, kind, due_on.isoformat(), target_value),
    )
    if cursor.lastrowid is None:
        raise RuntimeError("INSERT into goal_checkpoint did not produce a row id")
    return cursor.lastrowid


def live_checkpoints(conn: sqlite3.Connection, goal_id: int) -> list[sqlite3.Row]:
    """Every live Checkpoint of the Goal in `due_on` order, weight first on a tie."""
    return conn.execute(
        "SELECT * FROM goal_checkpoint_live WHERE goal_id = ? "
        "ORDER BY due_on, kind = 'strength', id",
        (goal_id,),
    ).fetchall()


def edit_checkpoint_target(
    conn: sqlite3.Connection, goal_id: int, checkpoint_id: int, target_value: object, today: date
) -> None:
    """D6: a weight Checkpoint's target, before its date passes. After it the
    window is finished and its verdict is a fold over it, so the edit is
    refused. The Goal's months must still move toward its target and end on it."""
    row = conn.execute(
        "SELECT * FROM goal_checkpoint_live WHERE id = ? AND goal_id = ?", (checkpoint_id, goal_id)
    ).fetchone()
    if row is None:
        raise LookupError(f"no live Checkpoint id={checkpoint_id} on goal {goal_id}")
    if row["kind"] != "weight":
        raise ValueError("only a weight Checkpoint has a target to edit")
    if today > date.fromisoformat(row["due_on"]):
        raise ValueError(f"the Checkpoint due {row['due_on']} has passed -- its verdict is closed")
    if not _is_int(target_value):
        raise ValueError(f"target_value must be an integer, got {target_value!r}")
    goal = get_live_goal_or_raise(conn, goal_id)
    targets = [
        target_value if r["id"] == checkpoint_id else r["target_value"]
        for r in live_checkpoints(conn, goal_id)
        if r["kind"] == "weight"
    ]
    validate_weight_targets(int(goal["start_value"]), int(goal["target_value"]), targets)
    if target_value == row["target_value"]:
        raise ValueError("target_value is unchanged -- nothing to save")
    conn.execute(
        "UPDATE goal_checkpoint SET target_value = ? WHERE id = ?", (target_value, checkpoint_id)
    )
    conn.commit()
