"""`AreaShare` renders only for an exactly-one-Area scope (ticket 27)."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi.testclient import TestClient

TODAY = date(2024, 6, 15)


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def test_single_area_scope_is_applicable(conn: sqlite3.Connection, client_factory):
    area_id = _area_id(conn, "Fitness")
    client: TestClient = client_factory(today=TODAY)
    response = client.get(
        "/widgets/area-share",
        params={"area_id": area_id, "since": "2024-06-01", "until": "2024-06-15"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["applicable"] is True
    assert body["area_id"] == area_id
    assert "share" in body


def test_multi_area_scope_is_not_applicable(conn: sqlite3.Connection, client_factory):
    fitness_id = _area_id(conn, "Fitness")
    work_id = _area_id(conn, "Work")
    client: TestClient = client_factory(today=TODAY)
    response = client.get(
        "/widgets/area-share",
        params={
            "area_id": [fitness_id, work_id],
            "since": "2024-06-01",
            "until": "2024-06-15",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["applicable"] is False
    assert "share" not in body


def test_all_areas_scope_is_not_applicable(client_factory):
    client: TestClient = client_factory(today=TODAY)
    response = client.get(
        "/widgets/area-share",
        params={"all_areas": True, "since": "2024-06-01", "until": "2024-06-15"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["applicable"] is False
