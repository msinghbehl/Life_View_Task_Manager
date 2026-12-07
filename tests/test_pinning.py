"""`pinned` lives on the entity row, never on a view (ticket 27;
LVTM-0010)."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.allowances import AllowancePeriod, Direction, create_allowance
from core.goals import GoalKind, create_goal
from core.habits import ScheduleKind, create_habit
from core.pinning import PinnableKind, is_pinned, set_pinned
from core.units import Unit


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def test_set_pinned_true_then_false_on_habit(conn: sqlite3.Connection):
    area_id = _area_id(conn, "Fitness")
    habit_id = create_habit(
        conn, area_id, "Gym", ScheduleKind.WEEKDAY_SET, date(2024, 1, 1), weekdays=[0, 2, 4]
    )
    assert is_pinned(conn, PinnableKind.HABIT, habit_id) is False
    set_pinned(conn, PinnableKind.HABIT, habit_id, True)
    assert is_pinned(conn, PinnableKind.HABIT, habit_id) is True
    set_pinned(conn, PinnableKind.HABIT, habit_id, False)
    assert is_pinned(conn, PinnableKind.HABIT, habit_id) is False


def test_set_pinned_on_allowance(conn: sqlite3.Connection):
    area_id = _area_id(conn, "Financial")
    allowance_id = create_allowance(
        conn, area_id, "Dining", Direction.CAP, AllowancePeriod.WEEK,
        Unit.USD, 5000, date(2024, 1, 1),
    )
    set_pinned(conn, PinnableKind.ALLOWANCE, allowance_id, True)
    assert is_pinned(conn, PinnableKind.ALLOWANCE, allowance_id) is True


def test_set_pinned_on_goal(conn: sqlite3.Connection):
    area_id = _area_id(conn, "Career")
    goal_id = create_goal(conn, area_id, "Ship it", GoalKind.OPEN_ENDED)
    set_pinned(conn, PinnableKind.GOAL, goal_id, True)
    assert is_pinned(conn, PinnableKind.GOAL, goal_id) is True


def test_set_pinned_on_area(conn: sqlite3.Connection):
    area_id = _area_id(conn, "Work")
    set_pinned(conn, PinnableKind.AREA, area_id, True)
    assert is_pinned(conn, PinnableKind.AREA, area_id) is True


def test_set_pinned_on_missing_entity_raises(conn: sqlite3.Connection):
    with pytest.raises(ValueError):
        set_pinned(conn, PinnableKind.HABIT, 999_999, True)


def test_is_pinned_on_missing_entity_raises(conn: sqlite3.Connection):
    with pytest.raises(ValueError):
        is_pinned(conn, PinnableKind.HABIT, 999_999)


def test_pinned_column_not_present_on_view_table(conn: sqlite3.Connection):
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(view)").fetchall()}
    assert "pinned" not in columns
