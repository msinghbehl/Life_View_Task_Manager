"""`GET /exercises`, `GET /exercises/{id}` (ticket 107c)."""
from __future__ import annotations

import sqlite3


def test_list_exercises_returns_paginated_summaries(conn: sqlite3.Connection, client_factory):
    client = client_factory()
    response = client.get("/exercises")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 584
    assert body["limit"] == 50
    assert body["offset"] == 0
    assert len(body["items"]) == 50
    first = body["items"][0]
    assert set(first) == {"id", "slug", "name", "force", "mechanic", "equipment", "level"}


def test_list_exercises_respects_limit_and_offset(conn: sqlite3.Connection, client_factory):
    client = client_factory()
    response = client.get("/exercises", params={"limit": 5, "offset": 10})
    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 5
    assert body["limit"] == 5
    assert body["offset"] == 10

    all_ids = client.get("/exercises", params={"limit": 200}).json()["items"]
    assert [row["id"] for row in body["items"]] == [row["id"] for row in all_ids[10:15]]


def test_list_exercises_filters_by_muscle(conn: sqlite3.Connection, client_factory):
    client = client_factory()
    response = client.get("/exercises", params={"muscle": "chest", "limit": 200})
    assert response.status_code == 200
    body = response.json()
    assert body["total"] > 0
    assert body["total"] < 584


def test_list_exercises_filters_by_equipment(conn: sqlite3.Connection, client_factory):
    client = client_factory()
    response = client.get("/exercises", params={"equipment": "dumbbell", "limit": 200})
    assert response.status_code == 200
    body = response.json()
    assert body["total"] > 0
    for row in body["items"]:
        assert row["equipment"] == "dumbbell"


def test_list_exercises_rejects_off_list_muscle_naming_legal_values(
    conn: sqlite3.Connection, client_factory
):
    client = client_factory()
    response = client.get("/exercises", params={"muscle": "chets"})
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert "chets" in detail
    assert "chest" in detail  # a legal value is actually named, not just "invalid"


def test_list_exercises_rejects_off_list_equipment_naming_legal_values(
    conn: sqlite3.Connection, client_factory
):
    client = client_factory()
    response = client.get("/exercises", params={"equipment": "laser sword"})
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert "laser sword" in detail
    assert "dumbbell" in detail


def test_list_exercises_q_filters_by_name_substring(conn: sqlite3.Connection, client_factory):
    client = client_factory()
    response = client.get("/exercises", params={"q": "barbell squat", "limit": 200})
    assert response.status_code == 200
    body = response.json()
    assert body["total"] >= 1
    for row in body["items"]:
        assert "barbell squat" in row["name"].lower()


def test_get_exercise_detail_returns_cues_images_and_muscles(
    conn: sqlite3.Connection, client_factory
):
    row = conn.execute("SELECT id FROM exercise WHERE slug = 'Barbell_Squat'").fetchone()
    exercise_id = row["id"]
    client = client_factory()
    response = client.get(f"/exercises/{exercise_id}")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == exercise_id
    assert body["name"] == "Barbell Squat"
    assert isinstance(body["cues"], list)
    assert isinstance(body["images"], list)
    assert "primary" in body["muscles"]
    assert "secondary" in body["muscles"]
    assert body["deleted"] is False


def test_get_exercise_detail_404s_for_unknown_id(conn: sqlite3.Connection, client_factory):
    client = client_factory()
    response = client.get("/exercises/999999")
    assert response.status_code == 404


def test_get_exercise_detail_still_returns_a_soft_deleted_exercise(
    conn: sqlite3.Connection, client_factory
):
    """A past Session's frozen `prescribed_set` may point at a retired
    exercise and still needs a name to render -- 404ing it here would
    break that read, exactly as `core.exercises.delete_exercise`'s own
    docstring reasons about `prescribed_set` never being reachable."""
    from core.exercises import delete_exercise

    row = conn.execute("SELECT id FROM exercise WHERE slug = 'Air_Bike'").fetchone()
    exercise_id = row["id"]
    delete_exercise(conn, exercise_id)

    client = client_factory()
    response = client.get(f"/exercises/{exercise_id}")
    assert response.status_code == 200
    assert response.json()["deleted"] is True
