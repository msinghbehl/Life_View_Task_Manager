"""`core.goal_overdue.list_overdue_goals` -- unit-level coverage of the
fold itself, separate from the HTTP serializer
(`tests/test_api_goals_overdue.py`)."""
from __future__ import annotations

import sqlite3
from datetime import date

from core.goal_extensions import MAX_EXTENSIONS, extend_goal
from core.goal_overdue import list_overdue_goals
from core.goals import GoalKind, create_goal


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def test_nothing_overdue_is_an_empty_list(conn: sqlite3.Connection):
    create_goal(conn, _area_id(conn), "Marathon", GoalKind.DATED, target_date=date(2027, 1, 1))
    assert list_overdue_goals(conn, date(2026, 6, 15)) == []


def test_a_soft_deleted_goal_never_appears_even_if_overdue(conn: sqlite3.Connection):
    from core.goals import delete_goal

    goal_id = create_goal(
        conn, _area_id(conn), "Marathon", GoalKind.DATED, target_date=date(2026, 1, 1)
    )
    delete_goal(conn, goal_id)
    assert list_overdue_goals(conn, date(2026, 6, 15)) == []


def test_days_overdue_and_slips_exhausted_are_folded_fresh(conn: sqlite3.Connection):
    goal_id = create_goal(
        conn, _area_id(conn), "Marathon", GoalKind.DATED, target_date=date(2026, 6, 1)
    )
    rows = list_overdue_goals(conn, date(2026, 6, 15))
    assert len(rows) == 1
    assert rows[0].goal_id == goal_id
    assert rows[0].days_overdue == 14
    assert rows[0].slips_exhausted is False

    for i in range(MAX_EXTENSIONS):
        extend_goal(conn, goal_id, date(2026, 6, 2 + i), f"reason {i}", date(2026, 1, 1))

    rows = list_overdue_goals(conn, date(2026, 6, 15))
    assert rows[0].slips_exhausted is True
