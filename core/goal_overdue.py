"""The Alert Zone's overdue-Goals fold (`GET /goals/overdue`,
`web/src/lib/goalsApi.ts::overdueGoalsApi`) -- a brand new module rather
than an edit to `core.goal_extensions`, which already owns `is_overdue`/
`slip_count`/`MAX_EXTENSIONS` and is off-limits this phase (another
agent is editing existing `core/` files concurrently).

Nothing here is stored (LVTM-0006): `days_overdue` and `slips_exhausted`
are folded fresh, on every call, from `core.goal_extensions`'s own
primitives plus `goal.target_date` -- there is no cached "is this Goal
overdue" column anywhere in this schema, and this module adds none.

Ordering follows the Alert Zone's own escalation rule, never a tuned
magnitude threshold (LVTM-0021, LVTM-0023): **slips-exhausted first**
(a Goal that has used all three Extends and genuinely cannot buy more
time), **then longest-overdue** within each bucket. ⚠️ Never ranked on
forgone XP -- LVTM-0023 names an Overdue Goal explicitly as a candidate
that scores zero on that axis, which would misplace it rather than rank
it correctly.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date

from core.goal_extensions import MAX_EXTENSIONS, is_overdue, slip_count
from core.goals import GoalKind


@dataclass(frozen=True)
class OverdueGoal:
    goal_id: int
    name: str
    area_id: int
    days_overdue: int
    slips_exhausted: bool


def list_overdue_goals(conn: sqlite3.Connection, today: date) -> list[OverdueGoal]:
    """Every Dated Goal that is `Active` and past its `target_date`,
    ordered slips-exhausted first then longest-overdue.

    Reads `goal_live` (excludes soft-deleted Goals, LVTM-0002) rather
    than `goal` directly -- a deleted Goal has no business surfacing in
    a live Alert Zone. `achieved_at`/`missed_at IS NULL` is checked here
    too, matching `core.goal_extensions.is_overdue`'s own settled-Goal
    exclusion, so a Goal explicitly marked Achieved or Missed never
    appears here regardless of how far its target_date has slipped
    (CONTEXT.md "Overdue": nothing auto-closes on this becoming true,
    but a Goal the user has already closed out by hand is not "still
    overdue" in any sense this list means)."""
    rows = conn.execute(
        "SELECT id, name, area_id, target_date FROM goal_live "
        "WHERE kind = ? AND achieved_at IS NULL AND missed_at IS NULL "
        "ORDER BY id",
        (GoalKind.DATED.value,),
    ).fetchall()

    overdue: list[OverdueGoal] = []
    for row in rows:
        goal_id = row["id"]
        if not is_overdue(conn, goal_id, today):
            continue
        target = date.fromisoformat(row["target_date"])
        days_overdue = (today - target).days
        overdue.append(
            OverdueGoal(
                goal_id=goal_id,
                name=row["name"],
                area_id=row["area_id"],
                days_overdue=days_overdue,
                slips_exhausted=slip_count(conn, goal_id) >= MAX_EXTENSIONS,
            )
        )

    overdue.sort(key=lambda g: (not g.slips_exhausted, -g.days_overdue, g.goal_id))
    return overdue
