"""View CRUD HTTP routes, and the referential-integrity/`Unsorted`
rejection rules reachable through them (ticket 27)."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi.testclient import TestClient

from core.areas import get_unsorted_area, retire_area

TODAY = date(2024, 6, 15)


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def test_create_and_get_view_round_trip(client_factory):
    client: TestClient = client_factory(today=TODAY)
    created = client.post("/views", json={"name": "Everything"}).json()
    assert created["all_areas"] is True

    fetched = client.get(f"/views/{created['id']}").json()
    assert fetched == created


def test_create_view_with_area_ids(conn: sqlite3.Connection, client_factory):
    fitness_id = _area_id(conn, "Fitness")
    client: TestClient = client_factory(today=TODAY)
    created = client.post("/views", json={"name": "Fitness", "area_ids": [fitness_id]}).json()
    assert created["all_areas"] is False
    assert created["area_ids"] == [fitness_id]


def test_create_view_with_empty_area_ids_is_400(client_factory):
    client: TestClient = client_factory(today=TODAY)
    response = client.post("/views", json={"name": "Ambiguous", "area_ids": []})
    assert response.status_code == 400


def test_create_view_naming_unsorted_is_400(conn: sqlite3.Connection, client_factory):
    unsorted_id = get_unsorted_area(conn)["id"]
    client: TestClient = client_factory(today=TODAY)
    response = client.post("/views", json={"name": "Bad", "area_ids": [unsorted_id]})
    assert response.status_code == 400


def test_widget_scope_naming_unsorted_is_400(conn: sqlite3.Connection, client_factory):
    unsorted_id = get_unsorted_area(conn)["id"]
    client: TestClient = client_factory(today=TODAY)
    response = client.get("/widgets/filtered-list", params={"area_id": unsorted_id})
    assert response.status_code == 400


def test_list_views_excludes_deleted(client_factory):
    client: TestClient = client_factory(today=TODAY)
    keep = client.post("/views", json={"name": "Keep"}).json()
    gone = client.post("/views", json={"name": "Gone"}).json()
    client.delete(f"/views/{gone['id']}")

    listed_ids = {v["id"] for v in client.get("/views").json()}
    assert keep["id"] in listed_ids
    assert gone["id"] not in listed_ids


def test_get_deleted_view_is_404(client_factory):
    client: TestClient = client_factory(today=TODAY)
    view = client.post("/views", json={"name": "Temp"}).json()
    client.delete(f"/views/{view['id']}")
    response = client.get(f"/views/{view['id']}")
    assert response.status_code == 404


def test_delete_unknown_view_is_404(client_factory):
    client: TestClient = client_factory(today=TODAY)
    response = client.delete("/views/999999")
    assert response.status_code == 404


def test_retiring_an_area_repoints_a_saved_view_reachable_over_http(
    conn: sqlite3.Connection, client_factory
):
    leisure_id = _area_id(conn, "Leisure")
    fitness_id = _area_id(conn, "Fitness")
    client: TestClient = client_factory(today=TODAY)

    view = client.post("/views", json={"name": "Leisure watch", "area_ids": [leisure_id]}).json()

    retire_area(conn, leisure_id, reassign_to_id=fitness_id)

    refetched = client.get(f"/views/{view['id']}").json()
    assert refetched["area_ids"] == [fitness_id]


def test_retire_with_existing_duplicate_scope_leaves_no_duplicate_row(
    conn: sqlite3.Connection, client_factory
):
    leisure_id = _area_id(conn, "Leisure")
    fitness_id = _area_id(conn, "Fitness")
    client: TestClient = client_factory(today=TODAY)

    view = client.post(
        "/views", json={"name": "Both", "area_ids": [leisure_id, fitness_id]}
    ).json()

    retire_area(conn, leisure_id, reassign_to_id=fitness_id)

    refetched = client.get(f"/views/{view['id']}").json()
    assert refetched["area_ids"] == [fitness_id]

    rows = conn.execute(
        "SELECT COUNT(*) AS n FROM view_area WHERE view_id = ?", (view["id"],)
    ).fetchone()["n"]
    assert rows == 1
