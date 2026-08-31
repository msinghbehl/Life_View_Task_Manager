"""Goal absorption (LVTM-0019) is per-surface, not global -- the ticket's
own named real bug, caught in spec, proven here in both directions.

Mechanical rule under test (`api_routes/goal_absorption.py`): a surface
renders a Goal block iff its scope names specific Areas
(`all_areas=False`, an "area view"); an all-Areas scope (`Today`) renders
no Goal block anywhere, so nothing is ever absorbed there.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi.testclient import TestClient

from core.goal_progress import LinkedKind, link_to_goal
from core.goals import GoalKind, create_goal
from core.habits import ScheduleKind, create_habit

TODAY = date(2024, 6, 15)


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _setup_linked_habit(conn: sqlite3.Connection) -> tuple[int, int, int]:
    area_id = _area_id(conn, "Fitness")
    habit_id = create_habit(
        conn, area_id, "Gym", ScheduleKind.WEEKDAY_SET, date(2024, 1, 1), weekdays=[0, 2, 4]
    )
    goal_id = create_goal(conn, area_id, "Lose 10 lbs", GoalKind.OPEN_ENDED)
    link_to_goal(conn, goal_id, LinkedKind.HABIT, habit_id)
    return area_id, habit_id, goal_id


def test_area_scoped_surface_absorbs_the_linked_habit_into_the_goal_block(
    conn: sqlite3.Connection, client_factory
):
    area_id, habit_id, goal_id = _setup_linked_habit(conn)
    client: TestClient = client_factory(today=TODAY)

    goal_response = client.get("/widgets/goal-progress", params={"area_id": area_id}).json()
    goal_block = next(g for g in goal_response["items"] if g["goal_id"] == goal_id)
    linked_habit_ids = {h["id"] for h in goal_block["linked"]["habits"]}
    assert habit_id in linked_habit_ids

    streak_response = client.get(
        "/widgets/streak-panel", params={"area_id": area_id, "entity_kind": "habit"}
    ).json()
    standalone_ids = {h["entity_id"] for h in streak_response["items"]}
    assert habit_id not in standalone_ids, (
        "a Habit linked to a Goal on an area-scoped surface must render only "
        "inside the Goal's block, never also standalone"
    )


def test_all_areas_surface_shows_the_same_habit_normally_today_renders_no_goal_block(
    conn: sqlite3.Connection, client_factory
):
    """The identical Habit, requested the way `Today` would (all_areas,
    no Goal block on that surface at all), shows up completely normally
    -- linking to a Goal must never make it vanish from `Today`."""
    _area_id_unused, habit_id, _goal_id = _setup_linked_habit(conn)
    client: TestClient = client_factory(today=TODAY)

    streak_response = client.get(
        "/widgets/streak-panel", params={"all_areas": True, "entity_kind": "habit"}
    ).json()
    standalone_ids = {h["entity_id"] for h in streak_response["items"]}
    assert habit_id in standalone_ids, (
        "goal absorption is per-surface -- an all_areas ('Today'-shaped) "
        "request renders no Goal block and must show the linked Habit normally"
    )


def test_linked_habit_from_a_different_area_is_badged(conn: sqlite3.Connection, client_factory):
    """LVTM-0019: how one thing reaches two Areas without a second tag."""
    fitness_id = _area_id(conn, "Fitness")
    personal_id = _area_id(conn, "Personal")
    habit_id = create_habit(
        conn, personal_id, "Sleep by 11pm", ScheduleKind.WEEKDAY_SET, date(2024, 1, 1),
        weekdays=[0, 1, 2, 3, 4, 5, 6],
    )
    goal_id = create_goal(conn, fitness_id, "Marathon training", GoalKind.OPEN_ENDED)
    link_to_goal(conn, goal_id, LinkedKind.HABIT, habit_id)

    client: TestClient = client_factory(today=TODAY)
    response = client.get("/widgets/goal-progress", params={"area_id": fitness_id}).json()
    goal_block = next(g for g in response["items"] if g["goal_id"] == goal_id)
    linked = next(h for h in goal_block["linked"]["habits"] if h["id"] == habit_id)
    assert linked["home_area_id"] == personal_id
    assert linked["badged_home_area"] is True
