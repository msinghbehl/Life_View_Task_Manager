"""Goal editing (ticket 32 Phase A).

Split out of `core/goals.py` to hold that file under the repo's 300-line
convention, matching the sibling `core/habits_edit.py` and
`core/items_edit.py`.

⚠️ `_validate_measure_edit` travels WITH `edit_goal` deliberately. It is
not a general-purpose validator -- it exists because `edit_goal` is one of
three write paths to `start_value`/`target_value` (with `create_goal` and
`core.goals_convert.convert_to_dated`, which `core.goal_plan.plan_goal`
calls), and `core.goal_readings.progress` divides by their difference. The
other two run `core.goals._validate_measure_fields`. A fourth write path
owes the same guard.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.areas import validate_area_id
from core.goals import GoalKind, get_live_goal_or_raise


def _validate_measure_edit(
    goal: sqlite3.Row, start_value: int | None, target_value: int | None
) -> None:
    """Guard the two measure columns against a partial or degenerate edit.

    Checks the values the row would END UP with, not the ones supplied --
    editing `target_value` alone must still be judged against the stored
    `start_value`, which is exactly the case that collapsed the
    denominator.
    """
    if goal["unit"] is None or goal["measure_kind"] is None:
        raise ValueError(
            "this Goal has no measure, so start_value and target_value "
            "cannot be set on it -- a Measured Goal's unit, measure_kind, "
            "start_value and target_value are all-or-nothing and are fixed "
            "at creation. Create a measured Goal instead."
        )
    for label, value in (("start_value", start_value), ("target_value", target_value)):
        if value is not None and (isinstance(value, bool) or not isinstance(value, int)):
            raise TypeError(f"{label} must be int, got {type(value).__name__}")

    resulting_start = start_value if start_value is not None else int(goal["start_value"])
    resulting_target = target_value if target_value is not None else int(goal["target_value"])
    if resulting_start == resulting_target:
        raise ValueError(
            "start_value and target_value must differ -- the progress "
            "formula divides by (target_value - start_value)"
        )


def _validate_countdown(goal: sqlite3.Row, countdown: object) -> None:
    """Ticket 147c D1: a bool, and only a Dated Goal may count down. An
    Open-ended Goal has no date to count to; switching one off is harmless."""
    if not isinstance(countdown, bool):
        raise ValueError(f"countdown must be true or false, got {countdown!r}")
    if countdown and GoalKind(goal["kind"]) is not GoalKind.DATED:
        raise ValueError(
            "only a Dated Goal can count down every morning -- an Open-ended "
            "Goal has no date to count to. Give it a date first (convert it "
            "to Dated), then switch the countdown on."
        )


def edit_goal(
    conn: sqlite3.Connection,
    goal_id: int,
    *,
    name: str | None = None,
    area_id: int | None = None,
    start_value: int | None = None,
    target_value: int | None = None,
    review_cadence_days: int | None = None,
    countdown: bool | None = None,
    today: date | None = None,
) -> None:
    """Edit Goal plain fields (D4: validation in core).

    ⚠️ `start_value`/`target_value` are plain fields but **not independent
    ones**. `core.goal_readings.progress` divides by
    `(target_value - start_value)` and carried a comment reasoning that
    "create_goal already refuses start_value == target_value, so this
    denominator is never zero" -- true until this function became a
    *second* write path to those columns. Editing one of them to equal the
    other collapsed the denominator and made `progress` raise
    `ZeroDivisionError` on every later read, which
    `api_routes/widgets/goals.py` and `api_routes/goal_absorption.py` do
    not catch: one PATCH permanently 500'd the Growth view, the Area page
    and the Goal block for that Goal. `_validate_measure_fields` already
    owned both rules; the bug was that this path never asked it.
    """
    goal = get_live_goal_or_raise(conn, goal_id)
    if name is not None:
        if not (name := name.strip()):
            raise ValueError("Goal name must not be empty")
    if area_id is not None:
        validate_area_id(conn, area_id)
    if review_cadence_days is not None and review_cadence_days < 1:
        raise ValueError("review_cadence_days must be positive")
    if start_value is not None or target_value is not None:
        _validate_measure_edit(goal, start_value, target_value)
    if countdown is not None:
        _validate_countdown(goal, countdown)
    # Explicit per-field updates, matching the idiom in habits_edit/items_edit
    if name is not None:
        conn.execute("UPDATE goal SET name = ? WHERE id = ?", (name, goal_id))
    if area_id is not None:
        conn.execute("UPDATE goal SET area_id = ? WHERE id = ?", (area_id, goal_id))
    if start_value is not None:
        conn.execute("UPDATE goal SET start_value = ? WHERE id = ?", (start_value, goal_id))
    if target_value is not None:
        conn.execute("UPDATE goal SET target_value = ? WHERE id = ?", (target_value, goal_id))
    if review_cadence_days is not None:
        conn.execute("UPDATE goal SET review_cadence_days = ? WHERE id = ?", (review_cadence_days, goal_id))
    if countdown is not None:
        conn.execute("UPDATE goal SET countdown = ? WHERE id = ?", (int(countdown), goal_id))
    fields = (name, area_id, start_value, target_value, review_cadence_days, countdown)
    if any(v is not None for v in fields):
        conn.commit()
