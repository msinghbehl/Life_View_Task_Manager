"""`GET /exercises`, `GET /exercises/{id}` (ticket 107c).

⚠️ The `conn` fixture (`tests/conftest.py`) is a freshly migrated, EMPTY
database -- nothing seeds the Exercise library for a test. Every test
below except the one marked "against the real vendored library" seeds a
small, hand-built set of exercises via `_seed_basic_exercises` (fast,
explicit, and the assertions become meaningful rather than magic numbers
tied to the 584-row dataset). Only one test imports the real
`data/exercises.json` -- importing 584 rows in every test is needless
cost, and `tests/test_exercises.py` already covers the importer itself in
depth.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from core.training.exercises_import import import_exercises

DATASET_PATH = Path(__file__).resolve().parent.parent / "data" / "exercises.json"


def _seed_exercise(
    conn: sqlite3.Connection,
    *,
    slug: str,
    name: str,
    muscles: list[tuple[str, str]],
    force: str = "push",
    mechanic: str = "compound",
    equipment: str = "barbell",
    level: str = "beginner",
    cues: list[str] | None = None,
    images: list[str] | None = None,
) -> int:
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, force, mechanic, equipment, level, "
        "cues_json, images_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            slug, name, force, mechanic, equipment, level,
            json.dumps(cues or []), json.dumps(images or []),
        ),
    )
    exercise_id = cursor.lastrowid
    conn.executemany(
        "INSERT INTO exercise_muscle (exercise_id, muscle, role) VALUES (?, ?, ?)",
        [(exercise_id, muscle, role) for muscle, role in muscles],
    )
    conn.commit()
    return exercise_id


def _seed_basic_exercises(conn: sqlite3.Connection) -> dict[str, int]:
    """Six hand-built exercises spanning distinct muscle/equipment
    combinations -- enough to exercise pagination, muscle/equipment
    filtering and name-substring search without touching the real
    584-row dataset."""
    ids = {}
    ids["Barbell_Squat"] = _seed_exercise(
        conn, slug="Barbell_Squat", name="Barbell Squat",
        muscles=[("quadriceps", "primary"), ("glutes", "secondary")],
        force="push", mechanic="compound", equipment="barbell", level="intermediate",
        cues=["Squat down.", "Stand back up."], images=["Barbell_Squat/0.jpg"],
    )
    ids["Air_Bike"] = _seed_exercise(
        conn, slug="Air_Bike", name="Air Bike",
        muscles=[("abdominals", "primary")],
        force="static", mechanic="isolation", equipment="body only", level="beginner",
    )
    ids["Dumbbell_Bench_Press"] = _seed_exercise(
        conn, slug="Dumbbell_Bench_Press", name="Dumbbell Bench Press",
        muscles=[("chest", "primary"), ("triceps", "secondary")],
        force="push", mechanic="compound", equipment="dumbbell", level="beginner",
    )
    ids["Dumbbell_Curl"] = _seed_exercise(
        conn, slug="Dumbbell_Curl", name="Dumbbell Curl",
        muscles=[("biceps", "primary")],
        force="pull", mechanic="isolation", equipment="dumbbell", level="beginner",
    )
    ids["Cable_Fly"] = _seed_exercise(
        conn, slug="Cable_Fly", name="Cable Fly",
        muscles=[("chest", "primary")],
        force="pull", mechanic="isolation", equipment="cable", level="beginner",
    )
    ids["Kettlebell_Swing"] = _seed_exercise(
        conn, slug="Kettlebell_Swing", name="Kettlebell Swing",
        muscles=[("glutes", "primary"), ("hamstrings", "secondary")],
        force="pull", mechanic="compound", equipment="kettlebells", level="intermediate",
    )
    return ids


def test_list_exercises_respects_limit_and_offset(conn: sqlite3.Connection, client_factory):
    _seed_basic_exercises(conn)
    client = client_factory()
    response = client.get("/exercises", params={"limit": 2, "offset": 2})
    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 2
    assert body["limit"] == 2
    assert body["offset"] == 2

    all_ids = client.get("/exercises", params={"limit": 200}).json()["items"]
    assert [row["id"] for row in body["items"]] == [row["id"] for row in all_ids[2:4]]


def test_list_exercises_filters_by_muscle(conn: sqlite3.Connection, client_factory):
    _seed_basic_exercises(conn)
    client = client_factory()
    response = client.get("/exercises", params={"muscle": "chest", "limit": 200})
    assert response.status_code == 200
    body = response.json()
    # Dumbbell_Bench_Press (primary) and Cable_Fly (primary) -- exactly 2.
    assert body["total"] == 2


def test_list_exercises_filters_by_equipment(conn: sqlite3.Connection, client_factory):
    _seed_basic_exercises(conn)
    client = client_factory()
    response = client.get("/exercises", params={"equipment": "dumbbell", "limit": 200})
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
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
    _seed_basic_exercises(conn)
    client = client_factory()
    response = client.get("/exercises", params={"q": "curl", "limit": 200})
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["name"] == "Dumbbell Curl"


def test_list_exercises_q_matches_words_and_ranks_the_closest_name_first(
    conn: sqlite3.Connection, client_factory
):
    _seed_basic_exercises(conn)
    client = client_factory()
    body = client.get("/exercises", params={"q": "db bench press", "limit": 200}).json()
    assert [row["name"] for row in body["items"]] == ["Dumbbell Bench Press", "Dumbbell Curl"]
    assert body["total"] == 2


def test_list_exercises_ranking_order_survives_pagination(
    conn: sqlite3.Connection, client_factory
):
    ids = _seed_basic_exercises(conn)
    late = _seed_exercise(
        conn, slug="Dumbbell_Press", name="Dumbbell Press",
        muscles=[("chest", "primary")], equipment="dumbbell",
    )
    client = client_factory()
    params = {"q": "dumbbell bench press", "limit": 200}
    full = [row["id"] for row in client.get("/exercises", params=params).json()["items"]]
    assert full == [ids["Dumbbell_Bench_Press"], late, ids["Dumbbell_Curl"]]

    first = client.get("/exercises", params={**params, "limit": 1}).json()
    second = client.get("/exercises", params={**params, "limit": 1, "offset": 1}).json()
    assert [row["id"] for row in first["items"]] == full[:1]
    assert [row["id"] for row in second["items"]] == full[1:2]
    assert first["total"] == second["total"] == 3


def test_list_exercises_q_with_no_matching_word_is_empty_with_total_zero(
    conn: sqlite3.Connection, client_factory
):
    _seed_basic_exercises(conn)
    body = client_factory().get("/exercises", params={"q": "zzqx"}).json()
    assert body["items"] == []
    assert body["total"] == 0


def test_list_exercises_q_with_only_dropped_words_is_not_a_filter(
    conn: sqlite3.Connection, client_factory
):
    _seed_basic_exercises(conn)
    body = client_factory().get("/exercises", params={"q": "x", "limit": 200}).json()
    assert body["total"] == 6


def test_get_exercise_detail_returns_cues_images_and_muscles(
    conn: sqlite3.Connection, client_factory
):
    ids = _seed_basic_exercises(conn)
    client = client_factory()
    response = client.get(f"/exercises/{ids['Barbell_Squat']}")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == ids["Barbell_Squat"]
    assert body["name"] == "Barbell Squat"
    assert body["cues"] == ["Squat down.", "Stand back up."]
    assert body["images"] == ["Barbell_Squat/0.jpg"]
    assert body["muscles"] == {"primary": ["quadriceps"], "secondary": ["glutes"]}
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
    break that read, exactly as `core.training.exercises.delete_exercise`'s own
    docstring reasons about `prescribed_set` never being reachable."""
    from core.training.exercises import delete_exercise

    ids = _seed_basic_exercises(conn)
    delete_exercise(conn, ids["Air_Bike"])

    client = client_factory()
    response = client.get(f"/exercises/{ids['Air_Bike']}")
    assert response.status_code == 200
    assert response.json()["deleted"] is True


@pytest.fixture(scope="module")
def _real_dataset() -> list[dict]:
    with open(DATASET_PATH) as handle:
        return json.load(handle)


def test_list_exercises_against_the_real_vendored_library_returns_584_total(
    conn: sqlite3.Connection, client_factory, _real_dataset: list[dict]
):
    """The one test in this file allowed to pay the cost of a full
    584-row import -- proves the route works end-to-end against the real
    seeded library shape, not just the hand-built fixture above."""
    import_exercises(conn, _real_dataset)
    client = client_factory()
    response = client.get("/exercises")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 584
    assert body["limit"] == 50
    assert body["offset"] == 0
    assert len(body["items"]) == 50
    first = body["items"][0]
    assert set(first) == {
        "id", "slug", "name", "force", "mechanic", "equipment", "level", "timed",
    }
