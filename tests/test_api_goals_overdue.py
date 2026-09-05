"""`GET /goals/overdue` (`core.goal_overdue`, `api_routes/goals_overdue.py`)
-- the Alert Zone's overdue-Goals list."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from fastapi.testclient import TestClient

from core.goal_extensions import MAX_EXTENSIONS, extend_goal
from core.goals import GoalKind, create_goal, mark_missed

TODAY = date(2026, 6, 15)


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _dated_goal(conn: sqlite3.Connection, name: str, target_date: date, area_label: str = "Fitness") -> int:
    return create_goal(conn, _area_id(conn, area_label), name, GoalKind.DATED, target_date=target_date)


def test_a_non_overdue_dated_goal_does_not_appear(conn: sqlite3.Connection, client_factory):
    _dated_goal(conn, "Not due yet", TODAY + timedelta(days=30))
    client: TestClient = client_factory(today=TODAY)
    assert client.get("/goals/overdue").json() == []


def test_an_overdue_dated_goal_appears_with_correct_days_overdue(
    conn: sqlite3.Connection, client_factory
):
    goal_id = _dated_goal(conn, "Marathon", date(2026, 6, 1))
    client: TestClient = client_factory(today=TODAY)

    rows = client.get("/goals/overdue").json()
    assert len(rows) == 1
    row = rows[0]
    assert row["goal_id"] == goal_id
    assert row["name"] == "Marathon"
    assert row["area_id"] == _area_id(conn, "Fitness")
    assert row["days_overdue"] == 14  # 2026-06-01 -> 2026-06-15
    assert row["slips_exhausted"] is False


def test_an_open_ended_goal_never_appears(conn: sqlite3.Connection, client_factory):
    create_goal(conn, _area_id(conn), "Read more", GoalKind.OPEN_ENDED)
    client: TestClient = client_factory(today=TODAY)
    assert client.get("/goals/overdue").json() == []


def test_a_settled_overdue_goal_does_not_appear(conn: sqlite3.Connection, client_factory):
    goal_id = _dated_goal(conn, "Marathon", date(2026, 6, 1))
    mark_missed(conn, goal_id, TODAY)
    client: TestClient = client_factory(today=TODAY)
    assert client.get("/goals/overdue").json() == []


def test_slips_exhausted_sorts_before_a_more_overdue_goal_with_slips_left(
    conn: sqlite3.Connection, client_factory
):
    # Goal A: exhausted its 3 extensions, only mildly overdue.
    goal_a = _dated_goal(conn, "Exhausted", date(2026, 1, 1), area_label="Fitness")
    for i in range(MAX_EXTENSIONS):
        extend_goal(conn, goal_a, date(2026, 1, 2 + i), f"reason {i}", date(2025, 12, 1))
    # target_date is now 2026-01-04, well before TODAY -- still overdue,
    # and every slip has been spent.

    # Goal B: far more overdue by days, but has slips left.
    goal_b = _dated_goal(conn, "Very overdue", date(2025, 1, 1), area_label="Financial")

    client: TestClient = client_factory(today=TODAY)
    rows = client.get("/goals/overdue").json()
    assert [r["goal_id"] for r in rows] == [goal_a, goal_b]
    assert rows[0]["slips_exhausted"] is True
    assert rows[1]["slips_exhausted"] is False
    # Confirm B really is the more-overdue one by raw day count, proving
    # the ordering is genuinely slips-first, not accidentally day-count.
    assert rows[1]["days_overdue"] > rows[0]["days_overdue"]


def test_within_the_same_slips_bucket_longest_overdue_sorts_first(
    conn: sqlite3.Connection, client_factory
):
    goal_recent = _dated_goal(conn, "Recently overdue", date(2026, 6, 10), area_label="Fitness")
    goal_old = _dated_goal(conn, "Long overdue", date(2026, 1, 1), area_label="Financial")

    client: TestClient = client_factory(today=TODAY)
    rows = client.get("/goals/overdue").json()
    assert [r["goal_id"] for r in rows] == [goal_old, goal_recent]
