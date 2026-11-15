"""The Goal Reading log and its two folds, `current_value` and
`progress` (ticket 25; CONTEXT.md "Reading"; LVTM-0011).

Split out of `core.goals` purely to keep each file under this project's
~300-line convention. The progress ladder, links and `pace` live in
`core.goal_progress`; the Review log and `is_stalled` live in
`core.goal_reviews` -- three siblings, one seam each, none an ownership
boundary.

Nothing here stores a `current_value` or a percentage (LVTM-0006); every
read folds `goal_reading` fresh.

⚠️ A Reading is deliberately **not** an Entry (LVTM-0011): nothing in
this module ever writes to, or reads from, `entry`/`entry_allowance`,
and a Reading never moves any Allowance's `Remaining` -- see
`tests/test_goal_readings.py`'s cross-check.

⚠️ No wall-clock calls anywhere in this module -- every function that
needs "today" takes it as an explicit `today` parameter.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from fractions import Fraction

from core.goals import MeasureKind, get_goal_or_raise, get_live_goal_or_raise
from core.sources import Source

# ---------------------------------------------------------------------------
# Readings -- append-only, voidable, goal-lifetime-scoped
# ---------------------------------------------------------------------------


def add_reading(
    conn: sqlite3.Connection,
    goal_id: int,
    amount: int,
    occurred_on: date,
    today: date,
    note: str | None = None,
    *,
    source: Source,
) -> int:
    """Record a Reading against a Measured Goal -- never against an
    unmeasured one, and never written to `entry`/`entry_allowance`
    (LVTM-0011). Inherits the Goal's unit; carries none of its own."""
    reading_id = add_reading_without_commit(
        conn, goal_id, amount, occurred_on, today, note, source=source
    )
    conn.commit()
    return reading_id


def add_reading_without_commit(
    conn: sqlite3.Connection,
    goal_id: int,
    amount: int,
    occurred_on: date,
    today: date,
    note: str | None = None,
    *,
    source: Source,
) -> int:
    """`add_reading` inside the caller's transaction (`core.goal_plan`)."""
    goal = get_live_goal_or_raise(conn, goal_id)
    if goal["measure_kind"] is None:
        raise ValueError(f"goal {goal_id} is not measured -- it cannot log a Reading")
    if isinstance(amount, bool) or not isinstance(amount, int):
        raise TypeError(f"amount must be int, got {type(amount).__name__}")
    if occurred_on > today:
        raise ValueError("cannot log a Reading for a future date")

    cursor = conn.execute(
        "INSERT INTO goal_reading (goal_id, amount, occurred_on, note, source) "
        "VALUES (?, ?, ?, ?, ?)",
        (goal_id, amount, occurred_on.isoformat(), note, source.value),
    )
    reading_id = cursor.lastrowid
    if reading_id is None:
        raise RuntimeError("INSERT into goal_reading did not produce a row id")
    return reading_id


def void_reading(conn: sqlite3.Connection, reading_id: int) -> None:
    """Void a mis-typed Reading (CONTEXT.md "Void") -- never
    hard-deleted; the fold skips it from here on."""
    row = conn.execute(
        "SELECT id FROM goal_reading WHERE id = ? AND voided_at IS NULL", (reading_id,)
    ).fetchone()
    if row is None:
        raise ValueError(f"no live reading id={reading_id}")
    conn.execute(
        "UPDATE goal_reading SET voided_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
        (reading_id,),
    )
    conn.commit()


def list_live_readings(conn: sqlite3.Connection, goal_id: int) -> list[sqlite3.Row]:
    """Every live Reading, oldest first -- the plain ordered series a
    chart (phase 7's `MeasureChart`) queries; this phase only guarantees
    it is queryable."""
    return conn.execute(
        "SELECT * FROM goal_reading_live WHERE goal_id = ? ORDER BY occurred_on, id",
        (goal_id,),
    ).fetchall()


def _latest_live_reading(conn: sqlite3.Connection, goal_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM goal_reading_live WHERE goal_id = ? "
        "ORDER BY occurred_on DESC, id DESC LIMIT 1",
        (goal_id,),
    ).fetchone()


def _sum_live_readings(conn: sqlite3.Connection, goal_id: int) -> int:
    row = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) AS total FROM goal_reading_live WHERE goal_id = ?",
        (goal_id,),
    ).fetchone()
    return int(row["total"])


# ---------------------------------------------------------------------------
# current_value / progress -- LVTM-0011's one formula, both directions
# ---------------------------------------------------------------------------


def current_value(conn: sqlite3.Connection, goal_id: int) -> int:
    """The folded `current` a Measured Goal's Readings resolve to --
    never stored (LVTM-0006/LVTM-0011).

    `level`: the latest live Reading's amount, or `start_value` if none
    yet logged. `sum`: `start_value + Σ(live readings)`. Voiding the
    latest Reading on a `level` Goal therefore falls back to the
    previous live one automatically -- this simply re-queries; voiding a
    middle Reading on a `level` Goal changes nothing, since only the
    latest live row is ever read."""
    goal = get_goal_or_raise(conn, goal_id)
    if goal["measure_kind"] is None:
        raise ValueError(f"goal {goal_id} is not measured -- it has no current_value")

    start_value = int(goal["start_value"])
    kind = MeasureKind(goal["measure_kind"])
    if kind is MeasureKind.LEVEL:
        latest = _latest_live_reading(conn, goal_id)
        return int(latest["amount"]) if latest is not None else start_value
    return start_value + _sum_live_readings(conn, goal_id)


def progress(conn: sqlite3.Connection, goal_id: int) -> Fraction:
    """`(current - start_value) / (target_value - start_value)` --
    LVTM-0011's one formula, ascending and descending alike, as an exact
    `Fraction`, never a `float`. May exceed 1 (clamp the bar, never the
    number); never auto-closes the Goal on crossing it."""
    goal = get_goal_or_raise(conn, goal_id)
    if goal["measure_kind"] is None:
        raise ValueError(f"goal {goal_id} is not measured -- it has no progress")

    start_value = int(goal["start_value"])
    target_value = int(goal["target_value"])
    current = current_value(conn, goal_id)
    # ⚠️ All three write paths refuse start_value == target_value --
    # `create_goal` and `core.goals_convert.convert_to_dated` (and so
    # `core.goal_plan.plan_goal`) via `_validate_measure_fields`, and
    # `edit_goal` via `_validate_measure_edit` -- so this denominator is
    # never zero. The edit guard was missing once, and a single PATCH
    # collapsing the two values made this line raise `ZeroDivisionError` on
    # every later read, 500ing every surface that draws a Goal. A fourth
    # write path to `start_value`/`target_value` owes the same check.
    return Fraction(current - start_value, target_value - start_value)


def measured_goals_awaiting_reading(
    conn: sqlite3.Connection, habit_id: int, day: date
) -> list[sqlite3.Row]:
    """Measured Goals this Habit serves that have no Reading yet on `day`.

    ⚠️ The link is data, never a hard-coded name. A Habit serves a Goal
    through `goal_link` (LVTM-0019, "a Goal absorbs what serves it"), so
    "Log weight" prompts for a weight because it is *linked to* the weight
    Goal -- not because anything matches on the word "weigh". Link a
    different Habit and it prompts instead, with no code change.

    Used to decide whether a completion receipt should ask for the
    number. Returns nothing once the day already has a Reading, so
    logging the weight in the same breath ("weighed in, 213 lbs") is
    never followed by a redundant question.
    """
    return conn.execute(
        """
        SELECT g.* FROM goal_live g
        JOIN goal_link_live gl ON gl.goal_id = g.id
        WHERE gl.entity_kind = 'habit'
          AND gl.entity_id = ?
          AND g.measure_kind IS NOT NULL
          AND NOT EXISTS (
              SELECT 1 FROM goal_reading_live r
              WHERE r.goal_id = g.id AND r.occurred_on = ?
          )
        ORDER BY g.id
        """,
        (habit_id, day.isoformat()),
    ).fetchall()
