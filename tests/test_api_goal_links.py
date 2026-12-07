"""Link/unlink a Habit or Allowance to a Goal from the web (U2).

A write that changes nothing must never answer ok: a double link is 409,
a double unlink 404. Unlink is a soft-delete (LVTM-0002) and a re-link
inserts a fresh live row beside the tombstone.
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.allowances import AllowancePeriod, Direction, create_allowance
from core.goal_progress import LinkedKind, linked_entity_ids
from core.goals import GoalKind, create_goal
from core.habits import ScheduleKind, create_habit
from core.items import Kind, complete_task, create_item, delete_item
from core.sources import Source
from core.units import Unit

TODAY = date(2026, 9, 28)


def _area(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


@pytest.fixture
def world(conn: sqlite3.Connection) -> dict[str, int]:
    fitness, finance = _area(conn, "Fitness"), _area(conn, "Financial")
    return {
        "goal": create_goal(conn, finance, "Save", GoalKind.OPEN_ENDED),
        "habit": create_habit(
            conn, fitness, "Gym", ScheduleKind.WEEKDAY_SET, date(2026, 8, 1), weekdays=[0, 2, 4]
        ),
        "allowance": create_allowance(
            conn, fitness, "Cals", Direction.CAP, AllowancePeriod.DAY, Unit.CALORIES, 2000,
            date(2026, 8, 1),
        ),
    }


def _link(client, goal, kind, entity_id):
    return client.post(f"/goals/{goal}/links", json={"entity_kind": kind, "entity_id": entity_id})


def test_link_crosses_areas_and_lands_in_goal_progress(conn, client_factory, world):
    client = client_factory(today=TODAY)
    r = _link(client, world["goal"], "habit", world["habit"])
    assert r.status_code == 201, r.text
    assert linked_entity_ids(conn, world["goal"], LinkedKind.HABIT) == [world["habit"]]
    items = client.get("/widgets/goal-progress?all_areas=true").json()["items"]
    goal = next(i for i in items if i["goal_id"] == world["goal"])
    assert [h["id"] for h in goal["linked"]["habits"]] == [world["habit"]]
    assert goal["linked"]["habits"][0]["badged_home_area"] is True


def test_linking_twice_is_409_not_ok(conn, client_factory, world):
    client = client_factory(today=TODAY)
    assert _link(client, world["goal"], "allowance", world["allowance"]).status_code == 201
    r = _link(client, world["goal"], "allowance", world["allowance"])
    assert r.status_code == 409
    assert "already linked" in r.json()["detail"]


@pytest.mark.parametrize(
    ("goal", "kind", "entity", "status"),
    [
        (9999, "habit", "habit", 404),
        ("goal", "habit", 9999, 404),
        ("goal", "allowance", 9999, 404),
        ("goal", "task", 9999, 404),
        ("goal", "bogus", 1, 400),
        ("goal", "habit", "x", 400),
        ("goal", "habit", True, 400),
        ("goal", "habit", 0, 400),
    ],
)
def test_link_refusals(conn, client_factory, world, goal, kind, entity, status):
    client = client_factory(today=TODAY)
    goal_id = world[goal] if isinstance(goal, str) else goal
    entity_id = world[entity] if entity in world else entity
    assert _link(client, goal_id, kind, entity_id).status_code == status


def test_unlink_soft_deletes_and_relink_inserts_a_fresh_row(conn, client_factory, world):
    client = client_factory(today=TODAY)
    _link(client, world["goal"], "habit", world["habit"])
    url = f"/goals/{world['goal']}/links/habit/{world['habit']}"
    assert client.delete(url).status_code == 200
    rows = conn.execute("SELECT id, deleted_at FROM goal_link").fetchall()
    assert len(rows) == 1 and rows[0]["deleted_at"] is not None
    assert linked_entity_ids(conn, world["goal"], LinkedKind.HABIT) == []

    assert client.delete(url).status_code == 404  # nothing left to unlink

    assert _link(client, world["goal"], "habit", world["habit"]).status_code == 201
    live = conn.execute("SELECT COUNT(*) AS n FROM goal_link_live").fetchone()["n"]
    total = conn.execute("SELECT COUNT(*) AS n FROM goal_link").fetchone()["n"]
    assert (live, total) == (1, 2)


def test_unlinking_a_never_linked_pair_is_404(conn, client_factory, world):
    client = client_factory(today=TODAY)
    r = client.delete(f"/goals/{world['goal']}/links/allowance/{world['allowance']}")
    assert r.status_code == 404


def _task(conn, kind=Kind.TASK, due=None):
    return create_item(
        conn, kind, "Open account", _area(conn, "Financial"), due, source=Source.WEB, today=TODAY
    )


def test_a_task_links_and_appears_in_goal_progress(conn, client_factory, world):
    client = client_factory(today=TODAY)
    task = _task(conn, due=date(2026, 10, 1))
    r = _link(client, world["goal"], "task", task)
    assert r.status_code == 201, r.text
    assert linked_entity_ids(conn, world["goal"], LinkedKind.TASK) == [task]
    items = client.get("/widgets/goal-progress?all_areas=true").json()["items"]
    goal = next(i for i in items if i["goal_id"] == world["goal"])
    linked = goal["linked"]["tasks"]
    assert [t["id"] for t in linked] == [task]
    assert (linked[0]["status"], linked[0]["due_date"]) == ("Open", "2026-10-01")


def test_linking_a_task_twice_is_409(conn, client_factory, world):
    client = client_factory(today=TODAY)
    task = _task(conn)
    assert _link(client, world["goal"], "task", task).status_code == 201
    assert _link(client, world["goal"], "task", task).status_code == 409


def test_a_deleted_task_cannot_be_linked(conn, client_factory, world):
    client = client_factory(today=TODAY)
    task = _task(conn)
    delete_item(conn, task)
    assert _link(client, world["goal"], "task", task).status_code == 404
    assert linked_entity_ids(conn, world["goal"], LinkedKind.TASK) == []


def test_an_idea_cannot_be_linked_as_a_task(conn, client_factory, world):
    client = client_factory(today=TODAY)
    assert _link(client, world["goal"], "task", _task(conn, Kind.IDEA)).status_code == 400


def test_a_done_task_may_be_linked_and_reads_done(conn, client_factory, world):
    client = client_factory(today=TODAY)
    task = _task(conn)
    complete_task(conn, task, completed_on=TODAY)
    assert _link(client, world["goal"], "task", task).status_code == 201
    items = client.get("/widgets/goal-progress?all_areas=true").json()["items"]
    goal = next(i for i in items if i["goal_id"] == world["goal"])
    assert goal["linked"]["tasks"][0]["status"] == "Done"


def test_unlinking_a_task_round_trips(conn, client_factory, world):
    client = client_factory(today=TODAY)
    task = _task(conn)
    _link(client, world["goal"], "task", task)
    assert client.delete(f"/goals/{world['goal']}/links/task/{task}").status_code == 200
    assert linked_entity_ids(conn, world["goal"], LinkedKind.TASK) == []
