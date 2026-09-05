"""`GET /areas` -- closes the gap `web/src/lib/gapApi.ts` documented
(ticket 28's forms had no real endpoint for area names)."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi.testclient import TestClient

from core.areas import get_unsorted_area, retire_area

TODAY = date(2024, 6, 15)


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def test_list_areas_returns_seed_areas_with_names(client_factory):
    client: TestClient = client_factory(today=TODAY)
    areas = client.get("/areas").json()
    names = {a["name"] for a in areas}
    assert names == {"Fitness", "Financial", "Work", "Career", "Personal", "Leisure"}
    assert all(a["pinned"] is False for a in areas)


def test_list_areas_excludes_unsorted(conn: sqlite3.Connection, client_factory):
    unsorted_id = get_unsorted_area(conn)["id"]
    client: TestClient = client_factory(today=TODAY)
    ids = {a["id"] for a in client.get("/areas").json()}
    assert unsorted_id not in ids


def test_list_areas_excludes_retired(conn: sqlite3.Connection, client_factory):
    leisure_id = _area_id(conn, "Leisure")
    fitness_id = _area_id(conn, "Fitness")
    retire_area(conn, leisure_id, reassign_to_id=fitness_id)

    client: TestClient = client_factory(today=TODAY)
    ids = {a["id"] for a in client.get("/areas").json()}
    assert leisure_id not in ids


def test_pinned_area_sorts_first(conn: sqlite3.Connection, client_factory):
    fitness_id = _area_id(conn, "Fitness")
    client: TestClient = client_factory(today=TODAY)
    client.patch(f"/pinning/area/{fitness_id}", json={"pinned": True})

    areas = client.get("/areas").json()
    assert areas[0]["id"] == fitness_id
    assert areas[0]["pinned"] is True
