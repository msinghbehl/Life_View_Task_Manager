"""Extend, the permanent slip count, and Overdue (ticket 25; CONTEXT.md
"Extend"/"Overdue"). Split out of `core.goals` purely to keep each file
under this project's ~300-line convention.

Nothing here stores a `slip_count`, a `stalled` flag or an `is_overdue`
flag (LVTM-0006) -- `slip_count` is a genuine `COUNT(*)` fold over
`goal_extension`, and `is_overdue` is a derived read off `target_date`
and the explicit `achieved_at`/`missed_at` facts, never a cached column.

⚠️ No wall-clock calls anywhere in this module -- every function that
needs "today" takes it as an explicit `today` parameter.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.goals import GoalKind, get_goal_or_raise, get_live_goal_or_raise

MAX_EXTENSIONS = 3


# ---------------------------------------------------------------------------
# Extend: permanent history, capped at three (CONTEXT.md "Extend")
# ---------------------------------------------------------------------------


def slip_count(conn: sqlite3.Connection, goal_id: int) -> int:
    """A genuine `COUNT(*)` fold over `goal_extension`, never a stored
    column (LVTM-0006) -- storing the count separately would be the
    exact "no stored counter" bug this project exists to avoid, since a
    row count over an append-only table is always trivially derivable."""
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM goal_extension WHERE goal_id = ?", (goal_id,)
    ).fetchone()
    return int(row["n"])


def extensions_for(conn: sqlite3.Connection, goal_id: int) -> list[sqlite3.Row]:
    """Every Extend event for this Goal, oldest first -- the permanent,
    displayed history of previous target dates (CONTEXT.md "Extend")."""
    return conn.execute(
        "SELECT * FROM goal_extension WHERE goal_id = ? ORDER BY created_at, id",
        (goal_id,),
    ).fetchall()


def extend_goal(
    conn: sqlite3.Connection, goal_id: int, new_target_date: date, reason: str, today: date
) -> int:
    """Append a Goal Extend event -- costs a written `reason`, always
    (CONTEXT.md "Extend"). Valid only for a still-Active Dated Goal that
    has not yet hit `MAX_EXTENSIONS` (3) successful extensions; the
    fourth call is refused, after which only Achieved or Missed remain.

    Never touches any XP -- overdue Goals and extensions cost nothing,
    ever (LVTM-0014); the slip count and this cap are the entire
    punishment."""
    goal = get_live_goal_or_raise(conn, goal_id)
    if GoalKind(goal["kind"]) is not GoalKind.DATED:
        raise ValueError("only a Dated Goal can be extended")
    if goal["achieved_at"] is not None or goal["missed_at"] is not None:
        raise ValueError(f"goal {goal_id} is already settled -- it cannot be extended")

    reason = reason.strip()
    if not reason:
        raise ValueError("Extend requires a written reason")

    if slip_count(conn, goal_id) >= MAX_EXTENSIONS:
        raise ValueError(
            f"goal {goal_id} has already been extended {MAX_EXTENSIONS} times "
            "-- only Achieved or Missed remain"
        )

    old_target_date = goal["target_date"]
    assert old_target_date is not None  # guaranteed by the DATED check above
    if new_target_date <= date.fromisoformat(old_target_date):
        raise ValueError("an extended target_date must be later than the current one")

    cursor = conn.execute(
        "INSERT INTO goal_extension (goal_id, old_target_date, new_target_date, reason) "
        "VALUES (?, ?, ?, ?)",
        (goal_id, old_target_date, new_target_date.isoformat(), reason),
    )
    extension_id = cursor.lastrowid
    if extension_id is None:
        raise RuntimeError("INSERT into goal_extension did not produce a row id")

    conn.execute("UPDATE goal SET target_date = ? WHERE id = ?", (new_target_date.isoformat(), goal_id))
    conn.commit()
    return extension_id


def convert_to_dated(conn: sqlite3.Connection, goal_id: int, target_date: date, today: date) -> None:
    """The one legal `open_ended -> dated` transition (CONTEXT.md
    "Open-ended Goal"). Clears `review_cadence_days` going forward --
    the Goal stops demanding Reviews and starts driving a countdown
    instead."""
    goal = get_live_goal_or_raise(conn, goal_id)
    if GoalKind(goal["kind"]) is not GoalKind.OPEN_ENDED:
        raise ValueError(f"goal {goal_id} is already Dated")
    if goal["achieved_at"] is not None or goal["missed_at"] is not None:
        raise ValueError(f"goal {goal_id} is already settled -- it cannot be converted")

    conn.execute(
        "UPDATE goal SET kind = ?, target_date = ?, review_cadence_days = NULL WHERE id = ?",
        (GoalKind.DATED.value, target_date.isoformat(), goal_id),
    )
    conn.commit()


# ---------------------------------------------------------------------------
# Overdue: a derived read, never a stored flag
# ---------------------------------------------------------------------------


def days_until_due(conn: sqlite3.Connection, goal_id: int, today: date) -> int:
    """Positive = days remaining, zero = due today, negative = days
    overdue -- the single signed figure a Dated Goal's countdown needs.
    Dated Goals only; raises for an Open-ended Goal, which has no date to
    count down."""
    goal = get_goal_or_raise(conn, goal_id)
    if GoalKind(goal["kind"]) is not GoalKind.DATED:
        raise ValueError(f"goal {goal_id} is Open-ended -- it has no target_date to count down")
    target = date.fromisoformat(goal["target_date"])
    return (target - today).days


def is_overdue(conn: sqlite3.Connection, goal_id: int, today: date) -> bool:
    """Whether a Dated Goal's target_date has passed with the Goal still
    un-settled. ⚠️ Nothing auto-closes on this becoming true -- the Goal
    stays `Active` (CONTEXT.md "Overdue") until an explicit
    `mark_achieved`/`mark_missed`/`extend_goal` call. Always `False` for
    an Open-ended Goal (it has no target_date) and for a settled one."""
    goal = get_goal_or_raise(conn, goal_id)
    if GoalKind(goal["kind"]) is not GoalKind.DATED:
        return False
    if goal["achieved_at"] is not None or goal["missed_at"] is not None:
        return False
    return days_until_due(conn, goal_id, today) < 0
