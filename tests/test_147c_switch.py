"""Ticket 147c D1 -- "Count down every morning", `goal.countdown`.

A plain column on the Goal edit whitelist (`PATCH /entities/goal/{id}`),
typed `Any` so a wrong type is refused in words, and switched on only for a
Dated Goal.
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.allowances import AllowancePeriod, Direction, create_allowance
from core.goals import GoalKind, create_goal, get_goal
from core.habits import ScheduleKind, create_habit
from core.units import Unit
from core.goals_edit import edit_goal

TODAY = date(2026, 11, 15)


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


def _dated(conn: sqlite3.Connection) -> int:
    return create_goal(conn, _area(conn), "Dated goal", GoalKind.DATED, target_date=date(2026, 12, 7))


def _open_ended(conn: sqlite3.Connection) -> int:
    return create_goal(conn, _area(conn), "Open goal", GoalKind.OPEN_ENDED)


def test_a_new_goal_is_off(conn: sqlite3.Connection) -> None:
    assert get_goal(conn, _dated(conn))["countdown"] == 0


def test_patch_switches_a_dated_goal_on_and_off(conn: sqlite3.Connection, client_factory) -> None:
    goal_id = _dated(conn)
    client = client_factory(TODAY)
    on = client.patch(f"/entities/goal/{goal_id}", json={"countdown": True})
    assert on.status_code == 200, on.text
    assert get_goal(conn, goal_id)["countdown"] == 1
    off = client.patch(f"/entities/goal/{goal_id}", json={"countdown": False})
    assert off.status_code == 200, off.text
    assert get_goal(conn, goal_id)["countdown"] == 0


def test_an_open_ended_goal_is_refused_in_words(conn: sqlite3.Connection, client_factory) -> None:
    goal_id = _open_ended(conn)
    response = client_factory(TODAY).patch(f"/entities/goal/{goal_id}", json={"countdown": True})
    assert response.status_code == 400
    assert "Dated" in response.json()["detail"]
    assert get_goal(conn, goal_id)["countdown"] == 0


def test_switching_an_open_ended_goal_off_is_allowed(conn: sqlite3.Connection) -> None:
    goal_id = _open_ended(conn)
    edit_goal(conn, goal_id, countdown=False)
    assert get_goal(conn, goal_id)["countdown"] == 0


@pytest.mark.parametrize("value", ["yes", 1, 0, "true", [True]], ids=["word", "one", "zero", "string", "list"])
def test_a_non_bool_is_a_400_not_a_422(conn: sqlite3.Connection, client_factory, value: object) -> None:
    goal_id = _dated(conn)
    response = client_factory(TODAY).patch(f"/entities/goal/{goal_id}", json={"countdown": value})
    assert response.status_code == 400, response.text
    assert "countdown must be true or false" in response.json()["detail"]
    assert get_goal(conn, goal_id)["countdown"] == 0


def test_countdown_belongs_to_a_goal_only(conn: sqlite3.Connection, client_factory) -> None:
    habit_id = create_habit(conn, _area(conn), "Gym", ScheduleKind.N_PER_WEEK, TODAY, n_per_week=3)
    allowance_id = create_allowance(
        conn, _area(conn), "Calories", Direction.CAP, AllowancePeriod.DAY, Unit.CALORIES, 2000, TODAY,
    )
    client = client_factory(TODAY)
    for kind, entity_id in (("habit", habit_id), ("allowance", allowance_id)):
        response = client.patch(f"/entities/{kind}/{entity_id}", json={"countdown": True})
        assert response.status_code == 400, response.text
        assert "belongs to a goal" in response.json()["detail"]


def test_core_refuses_an_open_ended_goal_and_a_non_bool(conn: sqlite3.Connection) -> None:
    with pytest.raises(ValueError, match="Dated"):
        edit_goal(conn, _open_ended(conn), countdown=True)
    with pytest.raises(ValueError, match="true or false"):
        edit_goal(conn, _dated(conn), countdown=1)  # type: ignore[arg-type]


def test_goal_progress_reports_the_switch(conn: sqlite3.Connection, client_factory) -> None:
    on, off = _dated(conn), _dated(conn)
    edit_goal(conn, on, countdown=True)
    items = client_factory(TODAY).get("/widgets/goal-progress", params={"all_areas": True}).json()["items"]
    assert {i["goal_id"]: i["countdown"] for i in items} == {on: True, off: False}
