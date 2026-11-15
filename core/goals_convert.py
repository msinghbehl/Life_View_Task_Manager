"""Convert: an Open-ended Goal gains a date, and optionally a measure, once
(ticket 147b D1; CONTEXT.md "Open-ended Goal"; LVTM-0038's amendment).

The Goal is converted in place, so its id, links and history survive, and
from then on it is an ordinary Dated (Measured) Goal: the Overdue scan,
`progress` and the bot's Measured-Goal list read it like any other.

⚠️ This is the THIRD write path to `start_value`/`target_value`, after
`create_goal` and `core.goals_edit.edit_goal`. `core.goal_readings.progress`
divides by their difference, so this path runs the same
`_validate_measure_fields` the other two run. A measure may be set here only
while the Goal has no live Reading: every Reading is a scaled integer in the
Goal's unit (LVTM-0007, LVTM-0011), and changing the unit under one would
silently re-read it.

⚠️ No wall-clock calls: `today` is a parameter.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.goals import GoalKind, MeasureKind, _validate_measure_fields, get_live_goal_or_raise
from core.units import Unit


def convert_without_commit(
    conn: sqlite3.Connection,
    goal_id: int,
    *,
    target_date: date,
    today: date,
    unit: Unit | None = None,
    measure_kind: MeasureKind | None = None,
    start_value: int | None = None,
    target_value: int | None = None,
) -> None:
    """Validate and write the conversion inside the caller's transaction.
    `core.goal_plan.plan_goal` is the other caller, which commits once."""
    goal = get_live_goal_or_raise(conn, goal_id)
    if GoalKind(goal["kind"]) is not GoalKind.OPEN_ENDED:
        raise ValueError(f"goal {goal_id} is already Dated")
    if goal["achieved_at"] is not None or goal["missed_at"] is not None:
        raise ValueError(f"goal {goal_id} is already settled -- it cannot be converted")
    readings = conn.execute(
        "SELECT COUNT(*) FROM goal_reading_live WHERE goal_id = ?", (goal_id,)
    ).fetchone()[0]
    if readings:
        raise ValueError(
            f"goal {goal_id} already has {readings} Reading(s) -- only a Goal with no "
            "Readings can be converted, since its measure would re-read them"
        )
    if target_date < today:
        raise ValueError(f"target_date {target_date.isoformat()} is in the past")
    _validate_measure_fields(unit, measure_kind, start_value, target_value)

    conn.execute(
        "UPDATE goal SET kind = ?, target_date = ?, review_cadence_days = NULL WHERE id = ?",
        (GoalKind.DATED.value, target_date.isoformat(), goal_id),
    )
    if unit is not None and measure_kind is not None:
        conn.execute(
            "UPDATE goal SET unit = ?, measure_kind = ?, start_value = ?, target_value = ? "
            "WHERE id = ?",
            (unit.value, measure_kind.value, start_value, target_value, goal_id),
        )


def convert_to_dated(
    conn: sqlite3.Connection,
    goal_id: int,
    *,
    target_date: date,
    today: date,
    unit: Unit | None = None,
    measure_kind: MeasureKind | None = None,
    start_value: int | None = None,
    target_value: int | None = None,
) -> None:
    """The one legal `open_ended -> dated` transition. Clears
    `review_cadence_days`: the Goal stops demanding Reviews and starts
    driving a countdown instead. Measure fields are all-or-nothing."""
    try:
        convert_without_commit(
            conn, goal_id, target_date=target_date, today=today, unit=unit,
            measure_kind=measure_kind, start_value=start_value, target_value=target_value,
        )
    except Exception:
        conn.rollback()
        raise
    conn.commit()
