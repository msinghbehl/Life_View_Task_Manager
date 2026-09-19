"""`POST /entities` -- closes the gap `web/src/lib/gapApi.ts` flagged
`NOT_YET_ON_SERVER` (ticket 28's `CreateEntityForm` had no route to
actually save to)."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi.testclient import TestClient

from core.goals import GoalKind, get_goal_or_raise
from core.habits import ScheduleKind, get_habit_or_raise, schedule_versions_for
from core.items import Kind, Status, create_item, delete_item, get_item_or_raise
from core.sources import Source

TODAY = date(2024, 6, 15)


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def test_create_weekday_set_habit(conn: sqlite3.Connection, client_factory):
    area_id = _area_id(conn, "Fitness")
    client: TestClient = client_factory(today=TODAY)

    response = client.post(
        "/entities",
        json={
            "kind": "habit",
            "name": "Walk/Run 20mins",
            "area_id": area_id,
            "schedule_kind": "weekday_set",
            "weekdays": [0, 2, 4],
        },
    )
    assert response.status_code == 201
    habit_id = response.json()["id"]

    habit = get_habit_or_raise(conn, habit_id)
    assert habit["name"] == "Walk/Run 20mins"
    version = schedule_versions_for(conn, habit_id)[0]
    assert ScheduleKind(version["schedule_kind"]) is ScheduleKind.WEEKDAY_SET
    assert version["weekdays"] == "0,2,4"


def test_create_n_per_week_habit(conn: sqlite3.Connection, client_factory):
    area_id = _area_id(conn, "Fitness")
    client: TestClient = client_factory(today=TODAY)

    response = client.post(
        "/entities",
        json={
            "kind": "habit",
            "name": "Gym",
            "area_id": area_id,
            "schedule_kind": "n_per_week",
            "n_per_week": 3,
        },
    )
    assert response.status_code == 201
    version = schedule_versions_for(conn, response.json()["id"])[0]
    assert version["n_per_week"] == 3


def test_create_habit_without_schedule_kind_is_400(conn: sqlite3.Connection, client_factory):
    area_id = _area_id(conn, "Fitness")
    client: TestClient = client_factory(today=TODAY)
    response = client.post(
        "/entities", json={"kind": "habit", "name": "Bad Habit", "area_id": area_id}
    )
    assert response.status_code == 400


def test_create_allowance(conn: sqlite3.Connection, client_factory):
    area_id = _area_id(conn, "Financial")
    client: TestClient = client_factory(today=TODAY)

    response = client.post(
        "/entities",
        json={
            "kind": "allowance",
            "name": "Takeout",
            "area_id": area_id,
            "direction": "cap",
            "period": "week",
            "amount": "50.00",
            "unit": "USD",
        },
    )
    assert response.status_code == 201
    allowance_id = response.json()["id"]

    row = conn.execute("SELECT * FROM allowance WHERE id = ?", (allowance_id,)).fetchone()
    assert row["name"] == "Takeout"
    bound = conn.execute(
        "SELECT amount FROM allowance_bound_version WHERE allowance_id = ?", (allowance_id,)
    ).fetchone()
    assert bound["amount"] == 5000


def test_create_allowance_missing_fields_is_400(conn: sqlite3.Connection, client_factory):
    area_id = _area_id(conn, "Financial")
    client: TestClient = client_factory(today=TODAY)
    response = client.post(
        "/entities", json={"kind": "allowance", "name": "Incomplete", "area_id": area_id}
    )
    assert response.status_code == 400


def test_create_task_is_dateless(conn: sqlite3.Connection, client_factory):
    area_id = _area_id(conn, "Work")
    client: TestClient = client_factory(today=TODAY)

    response = client.post(
        "/entities", json={"kind": "task", "name": "Renew passport", "area_id": area_id}
    )
    assert response.status_code == 201
    item = get_item_or_raise(conn, response.json()["id"])
    assert Kind(item["kind"]) is Kind.TASK
    assert item["due_date"] is None


def test_create_goal_is_open_ended_and_unmeasured(conn: sqlite3.Connection, client_factory):
    area_id = _area_id(conn, "Career")
    client: TestClient = client_factory(today=TODAY)

    response = client.post(
        "/entities", json={"kind": "goal", "name": "Get promoted", "area_id": area_id}
    )
    assert response.status_code == 201
    goal = get_goal_or_raise(conn, response.json()["id"])
    assert GoalKind(goal["kind"]) is GoalKind.OPEN_ENDED
    assert goal["target_date"] is None
    assert goal["unit"] is None


def test_create_with_unknown_area_is_400(conn: sqlite3.Connection, client_factory):
    client: TestClient = client_factory(today=TODAY)
    response = client.post(
        "/entities", json={"kind": "task", "name": "Orphan", "area_id": 999999}
    )
    assert response.status_code == 400


def test_promote_idea_to_habit_links_the_source_item(conn: sqlite3.Connection, client_factory):
    area_id = _area_id(conn, "Fitness")
    idea_id = create_item(conn, Kind.IDEA, "start running", area_id, source=Source.SCRIPT)
    client: TestClient = client_factory(today=TODAY)

    response = client.post(
        "/entities",
        json={
            "kind": "habit",
            "name": "Run",
            "area_id": area_id,
            "from_item_id": idea_id,
            "schedule_kind": "n_per_week",
            "n_per_week": 2,
        },
    )
    assert response.status_code == 201
    habit_id = response.json()["id"]

    source = get_item_or_raise(conn, idea_id)
    assert Status(source["status"]) is Status.PROMOTED
    assert source["promoted_to_id"] == habit_id


def test_promote_into_allowance_is_rejected(conn: sqlite3.Connection, client_factory):
    area_id = _area_id(conn, "Financial")
    idea_id = create_item(conn, Kind.IDEA, "budget takeout", area_id, source=Source.SCRIPT)
    client: TestClient = client_factory(today=TODAY)

    response = client.post(
        "/entities",
        json={
            "kind": "allowance",
            "name": "Takeout",
            "area_id": area_id,
            "from_item_id": idea_id,
            "direction": "cap",
            "period": "week",
            "amount": "50.00",
            "unit": "USD",
        },
    )
    assert response.status_code == 400
    # Rejected before creating anything -- no orphaned Allowance row.
    assert conn.execute("SELECT COUNT(*) AS n FROM allowance").fetchone()["n"] == 0
    source = get_item_or_raise(conn, idea_id)
    assert Status(source["status"]) is Status.OPEN


def test_a_failed_promote_leaves_no_orphaned_entity(conn: sqlite3.Connection, client_factory):
    """Regression: each `core` create commits internally and `core.promote`
    needs its target to exist first, so a promote rejected AFTER creation
    returned 400 while leaving a fully-committed Habit behind forever. Only
    the Allowance case was pre-checked; every other rejection leaked."""
    area_id = _area_id(conn, "Fitness")
    idea_id = create_item(conn, Kind.IDEA, "start running", area_id, source=Source.SCRIPT)
    delete_item(conn, idea_id)  # soft-deleted: no longer a legal Promote source

    client: TestClient = client_factory(today=TODAY)
    response = client.post(
        "/entities",
        json={
            "kind": "habit",
            "name": "Run",
            "area_id": area_id,
            "from_item_id": idea_id,
            "schedule_kind": "n_per_week",
            "n_per_week": 2,
        },
    )

    assert response.status_code == 400
    assert conn.execute("SELECT COUNT(*) AS n FROM habit").fetchone()["n"] == 0
    assert conn.execute("SELECT COUNT(*) AS n FROM habit_schedule_version").fetchone()["n"] == 0
