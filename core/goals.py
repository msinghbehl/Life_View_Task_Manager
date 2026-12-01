"""Goal entity row and its explicit-only lifecycle (ticket 25;
CONTEXT.md "Commitments" -> "Goal"). Extend/slip-count/Overdue live in
`core.goal_extensions`; the Reading log, progress folds, links and
Reviews live in `core.goal_readings`/`core.goal_progress`/
`core.goal_reviews` -- all split out purely to keep each file under this
project's ~300-line convention, the same way phase 3 split Habit into
`core.habits` + `core.habit_log`. The seam here is "entity row and
settlement" vs. "everything else", not an ownership boundary of any
kind.

Nothing here stores a `current_value`, a `slip_count`, a `stalled` flag
or an `is_overdue` flag (LVTM-0006) -- see the sibling modules for the
folds that answer those questions live, and
`tests/test_no_stored_counters.py` for the schema-inspecting proof.

⚠️ No wall-clock calls anywhere in this module -- every function that
needs "today" takes it as an explicit `today: date` parameter.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from enum import Enum

from core.areas import validate_area_id
from core.repair_hooks import on_backfill, on_forgone_change
from core.units import Unit


class GoalKind(Enum):
    """A Dated Goal drives a countdown off a required `target_date`; an
    Open-ended Goal carries a review cadence instead. `convert_to_dated`
    (`core.goals_convert`) is the one legal `open_ended -> dated`
    transition."""

    DATED = "dated"
    OPEN_ENDED = "open_ended"


class MeasureKind(Enum):
    """Whether a Measured Goal's Readings add up (`sum`) or replace one
    another (`level`) -- a fold, not a kind of Goal (LVTM-0011)."""

    SUM = "sum"
    LEVEL = "level"


class GoalStatus(Enum):
    """Read directly off `achieved_at`/`missed_at` -- these are explicit
    facts recorded only by `mark_achieved`/`mark_missed`, never derived
    from a log, so exposing them as a plain enum (rather than a fold) is
    not a LVTM-0006 violation: nothing here is *computed* from other
    rows."""

    ACTIVE = "active"
    ACHIEVED = "achieved"
    MISSED = "missed"


DEFAULT_REVIEW_CADENCE_DAYS = 30


# ---------------------------------------------------------------------------
# Goal row
# ---------------------------------------------------------------------------


def get_goal(conn: sqlite3.Connection, goal_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM goal WHERE id = ?", (goal_id,)).fetchone()


def get_goal_or_raise(conn: sqlite3.Connection, goal_id: int) -> sqlite3.Row:
    row = get_goal(conn, goal_id)
    if row is None:
        raise ValueError(f"Goal id={goal_id} does not exist")
    return row


def get_live_goal_or_raise(conn: sqlite3.Connection, goal_id: int) -> sqlite3.Row:
    """Like `get_goal_or_raise`, but additionally rejects a soft-deleted
    Goal -- for **write** paths only. Read paths must keep returning a
    soft-deleted row (LVTM-0002)."""
    row = get_goal_or_raise(conn, goal_id)
    if row["deleted_at"] is not None:
        raise ValueError(f"goal {goal_id} is soft-deleted -- cannot write against it")
    return row


def _validate_measure_fields(
    unit: Unit | None,
    measure_kind: MeasureKind | None,
    start_value: int | None,
    target_value: int | None,
) -> None:
    """All four measured fields are all-or-nothing (ticket 25)."""
    provided = [unit, measure_kind, start_value, target_value]
    if all(v is None for v in provided):
        return
    if any(v is None for v in provided):
        raise ValueError(
            "a Measured Goal's unit, measure_kind, start_value and "
            "target_value must be set together, or not at all"
        )
    for label, value in (("start_value", start_value), ("target_value", target_value)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{label} must be int, got {type(value).__name__}")
    if start_value == target_value:
        raise ValueError(
            "start_value and target_value must differ -- the progress "
            "formula divides by (target_value - start_value)"
        )


def create_goal(
    conn: sqlite3.Connection,
    area_id: int,
    name: str,
    kind: GoalKind,
    *,
    target_date: date | None = None,
    review_cadence_days: int | None = None,
    unit: Unit | None = None,
    measure_kind: MeasureKind | None = None,
    start_value: int | None = None,
    target_value: int | None = None,
) -> int:
    """Create a Goal, Dated or Open-ended, with or without a measure.

    A Dated Goal requires `target_date` and rejects `review_cadence_days`
    (it has no reviews). An Open-ended Goal rejects `target_date` and
    defaults `review_cadence_days` to `DEFAULT_REVIEW_CADENCE_DAYS` (30)
    when not supplied -- CONTEXT.md "Review". Measured fields are
    all-or-nothing (`_validate_measure_fields`)."""
    name = name.strip()
    if not name:
        raise ValueError("Goal name must not be empty")
    validate_area_id(conn, area_id)
    _validate_measure_fields(unit, measure_kind, start_value, target_value)

    if kind is GoalKind.DATED:
        if target_date is None:
            raise ValueError("a Dated Goal requires a target_date")
        if review_cadence_days is not None:
            raise ValueError("a Dated Goal does not take a review_cadence_days")
        target_date_text: str | None = target_date.isoformat()
        cadence: int | None = None
    elif kind is GoalKind.OPEN_ENDED:
        if target_date is not None:
            raise ValueError("an Open-ended Goal must not have a target_date")
        target_date_text = None
        cadence = review_cadence_days if review_cadence_days is not None else DEFAULT_REVIEW_CADENCE_DAYS
        if cadence < 1:
            raise ValueError("review_cadence_days must be a positive integer")
    else:  # pragma: no cover - defensive, Enum exhausts the real cases
        raise ValueError(f"unknown goal kind {kind!r}")

    cursor = conn.execute(
        "INSERT INTO goal "
        "(area_id, name, kind, target_date, review_cadence_days, "
        " unit, measure_kind, start_value, target_value) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            area_id,
            name,
            kind.value,
            target_date_text,
            cadence,
            unit.value if unit is not None else None,
            measure_kind.value if measure_kind is not None else None,
            start_value,
            target_value,
        ),
    )
    goal_id = cursor.lastrowid
    if goal_id is None:
        raise RuntimeError("INSERT into goal did not produce a row id")
    conn.commit()
    return goal_id


def delete_goal(conn: sqlite3.Connection, goal_id: int) -> None:
    """Soft-delete a Goal (LVTM-0002)."""
    row = get_goal_or_raise(conn, goal_id)
    if row["deleted_at"] is not None:
        raise ValueError(f"goal {goal_id} is already deleted")
    conn.execute(
        "UPDATE goal SET deleted_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
        (goal_id,),
    )
    conn.commit()


def goal_status(conn: sqlite3.Connection, goal_id: int) -> GoalStatus:
    goal = get_goal_or_raise(conn, goal_id)
    if goal["achieved_at"] is not None:
        return GoalStatus.ACHIEVED
    if goal["missed_at"] is not None:
        return GoalStatus.MISSED
    return GoalStatus.ACTIVE


def mark_achieved(conn: sqlite3.Connection, goal_id: int, today: date) -> None:
    """Explicit-only (LVTM-0011's "reaching the target is a prompt, not
    a state change") -- never called automatically by any fold in this
    package.

    Ticket 26/30 wiring: `core.economy.goal_task_units.fold_goal_economy`
    prices exactly one earned event here, dated at `achieved_at` (i.e.
    `today`), so this calls `core.repair_hooks.on_backfill` -- an
    ADVANCE, never a Correction: a Goal can only ever be marked Achieved
    once (the guard above), so there is no existing earned event this
    call could retract, only a new one it can add.

    Only a dated Goal is closed (ticket 161): an Open-ended Goal has no
    target to meet, so this raises `ValueError` for one."""
    goal = get_live_goal_or_raise(conn, goal_id)
    if goal["kind"] != GoalKind.DATED.value:
        raise ValueError(
            f"goal {goal_id} is open-ended: only a dated Goal is closed; an open-ended one is reviewed"
        )
    if goal["achieved_at"] is not None:
        raise ValueError(f"goal {goal_id} is already marked Achieved")
    if goal["missed_at"] is not None:
        raise ValueError(f"goal {goal_id} is already marked Missed")
    conn.execute("UPDATE goal SET achieved_at = ? WHERE id = ?", (today.isoformat(), goal_id))
    conn.commit()
    on_backfill(conn, today, today)


def mark_missed(conn: sqlite3.Connection, goal_id: int, today: date) -> None:
    """Explicit-only, exactly like `mark_achieved` -- an Overdue Goal
    never auto-closes (CONTEXT.md "Overdue").

    Ticket 26/30 wiring: `fold_goal_economy` prices this Goal's one
    possible Forgone unit at `target_date`, not `missed_at` (see that
    module's own docstring on why -- pricing at the acknowledgment date
    would look up the wrong as-of rate). `core.repair_hooks
    .on_forgone_change` therefore queues a coaching-note regeneration for
    `target_date`'s month and queues nothing else:
    a Forgone unit never contributes to `_all_time_positive_xp`.

    Only a dated Goal is closed (ticket 161): an Open-ended Goal has no
    target to miss, so this raises `ValueError` for one."""
    goal = get_live_goal_or_raise(conn, goal_id)
    if goal["kind"] != GoalKind.DATED.value:
        raise ValueError(
            f"goal {goal_id} is open-ended: only a dated Goal is closed; an open-ended one is reviewed"
        )
    if goal["missed_at"] is not None:
        raise ValueError(f"goal {goal_id} is already marked Missed")
    if goal["achieved_at"] is not None:
        raise ValueError(f"goal {goal_id} is already marked Achieved")
    conn.execute("UPDATE goal SET missed_at = ? WHERE id = ?", (today.isoformat(), goal_id))
    conn.commit()
    on_forgone_change(conn, date.fromisoformat(goal["target_date"]))
