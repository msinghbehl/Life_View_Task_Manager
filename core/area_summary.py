"""One Area's row on the Areas hub -- counts, up to two highlight facts,
the last seven days' Marks and the best current Habit streak.

⚠️ Nothing here is stored (LVTM-0006). Every figure is a call into the
same folds the Area page's widgets read, so the hub can never disagree
with the page it links to. The week is `mark_for_day` cut to one Area
(LVTM-0022), never a second account of the same days.

Highlight order is fixed -- a measured Goal's progress, the tightest live
Allowance, a dated Goal's countdown -- and at most two survive, so a row
stays one short line.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from fractions import Fraction
from typing import Any

from core.allowance_log import current_bound, is_paused_on, remaining
from core.allowances import has_started_by
from core.economy.heatmap import mark_for_day
from core.goal_readings import progress
from core.goals import GoalKind, GoalStatus, goal_status
from core.habit_log import current_streak

MAX_HIGHLIGHTS = 2
WEEK_DAYS = 7


def _percent(fraction: Fraction) -> int:
    """Nearest whole percent, half up, in exact integer arithmetic."""
    return (200 * fraction.numerator + fraction.denominator) // (2 * fraction.denominator)


def _live(conn: sqlite3.Connection, table: str, area_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        f"SELECT * FROM {table} WHERE area_id = ? ORDER BY id", (area_id,)
    ).fetchall()


def _live_allowances(conn: sqlite3.Connection, area_id: int, today: date) -> list[sqlite3.Row]:
    return [
        r
        for r in _live(conn, "allowance_live", area_id)
        if (r["archived_from"] is None or r["archived_from"] > today.isoformat())
        and has_started_by(conn, r["id"], today)
    ]


def _goal_progress_highlight(goals: list[sqlite3.Row]) -> Any:
    measured = [g for g in goals if g["measure_kind"] is not None]
    measured.sort(key=lambda g: (not g["pinned"], g["id"]))
    return measured[0] if measured else None


def _tightest_allowance(
    conn: sqlite3.Connection, allowances: list[sqlite3.Row], today: date
) -> dict[str, object] | None:
    best: tuple[Fraction, sqlite3.Row, int] | None = None
    for row in allowances:
        if is_paused_on(conn, row["id"], today):
            continue
        bound = current_bound(conn, row["id"], today)
        if bound <= 0:
            continue
        left = remaining(conn, row["id"], today)
        share = Fraction(left, bound)
        if best is None or share < best[0]:
            best = (share, row, left)
    if best is None:
        return None
    _, row, left = best
    return {
        "kind": "allowance_remaining",
        "name": row["name"],
        "direction": row["direction"],
        "period": row["period"],
        "unit": row["unit"],
        "remaining": left,
    }


def _highlights(
    conn: sqlite3.Connection, goals: list[sqlite3.Row], allowances: list[sqlite3.Row], today: date
) -> list[dict[str, object]]:
    found: list[dict[str, object]] = []
    measured = _goal_progress_highlight(goals)
    if measured is not None:
        found.append(
            {
                "kind": "goal_progress",
                "name": measured["name"],
                "percent": _percent(progress(conn, measured["id"], today=today)),
            }
        )
    tight = _tightest_allowance(conn, allowances, today)
    if tight is not None:
        found.append(tight)
    dated = [
        g
        for g in goals
        if g["kind"] == GoalKind.DATED.value
        and g is not measured
        and g["target_date"] >= today.isoformat()
    ]
    dated.sort(key=lambda g: (g["target_date"], g["id"]))
    if dated:
        found.append(
            {
                "kind": "goal_due",
                "name": dated[0]["name"],
                "days_left": (date.fromisoformat(dated[0]["target_date"]) - today).days,
            }
        )
    return found[:MAX_HIGHLIGHTS]


def _best_streak(
    conn: sqlite3.Connection, habits: list[sqlite3.Row], today: date
) -> dict[str, object] | None:
    best: tuple[int, str] | None = None
    for row in habits:
        days = current_streak(conn, row["id"], today)
        if days > 0 and (best is None or days > best[0]):
            best = (days, row["name"])
    return None if best is None else {"name": best[1], "days": best[0]}


def area_summary(conn: sqlite3.Connection, area_id: int, today: date) -> dict[str, object]:
    goals = [
        g for g in _live(conn, "goal_live", area_id) if goal_status(conn, g["id"]) is GoalStatus.ACTIVE
    ]
    habits = _live(conn, "habit_live", area_id)
    allowances = _live_allowances(conn, area_id, today)
    days = [today - timedelta(days=n) for n in range(WEEK_DAYS - 1, -1, -1)]
    return {
        "area_id": area_id,
        "counts": {"goals": len(goals), "habits": len(habits), "allowances": len(allowances)},
        "highlights": _highlights(conn, goals, allowances, today),
        "week": [
            {"date": d.isoformat(), "state": mark_for_day(conn, d, area_id=area_id).value}
            for d in days
        ],
        "best_streak": _best_streak(conn, habits, today),
    }
