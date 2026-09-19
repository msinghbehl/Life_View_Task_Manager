"""Pinning an entity moves it first on every surface it appears on, from
one write to its own row -- never a per-view setting (ticket 27)."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi.testclient import TestClient

from core.allowance_log import check_breach
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.entries import create_entry
from core.units import Unit
from core.sources import Source

TODAY = date(2024, 6, 15)


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def test_pinning_an_allowance_moves_it_first_in_remaining_gauge(
    conn: sqlite3.Connection, client_factory
):
    area_id = _area_id(conn, "Financial")
    # A breached Allowance would otherwise sort first -- pinning the other
    # one must still put it ahead.
    breached_id = create_allowance(
        conn, area_id, "Takeout", Direction.CAP, AllowancePeriod.DAY, Unit.USD, 1000, date(2024, 1, 1)
    )
    create_entry(conn, 5000, Unit.USD, TODAY, [breached_id], today=TODAY, source=Source.SCRIPT)
    assert check_breach(conn, breached_id, TODAY) is True

    other_id = create_allowance(
        conn, area_id, "Groceries", Direction.CAP, AllowancePeriod.DAY, Unit.USD, 5000, date(2024, 1, 1)
    )

    client: TestClient = client_factory(today=TODAY)

    # Before pinning: the breached one sorts first.
    before = client.get("/widgets/remaining-gauge", params={"area_id": area_id}).json()
    assert before["items"][0]["allowance_id"] == breached_id

    patch = client.patch(f"/pinning/allowance/{other_id}", json={"pinned": True})
    assert patch.status_code == 200

    after = client.get("/widgets/remaining-gauge", params={"area_id": area_id}).json()
    assert after["items"][0]["allowance_id"] == other_id
    assert after["items"][0]["pinned"] is True


def test_pinning_a_goal_moves_it_first_in_goal_progress(conn: sqlite3.Connection, client_factory):
    from core.goals import GoalKind, create_goal

    area_id = _area_id(conn, "Career")
    first_id = create_goal(conn, area_id, "Alpha goal", GoalKind.OPEN_ENDED)
    second_id = create_goal(conn, area_id, "Beta goal", GoalKind.OPEN_ENDED)

    client: TestClient = client_factory(today=TODAY)
    before = client.get("/widgets/goal-progress", params={"area_id": area_id}).json()
    assert before["items"][0]["goal_id"] == first_id

    client.patch(f"/pinning/goal/{second_id}", json={"pinned": True})

    after = client.get("/widgets/goal-progress", params={"area_id": area_id}).json()
    assert after["items"][0]["goal_id"] == second_id
    assert after["items"][0]["pinned"] is True


def test_pinning_persists_across_scopes_never_a_per_view_setting(
    conn: sqlite3.Connection, client_factory
):
    """One write to the entity row, not a view -- pinning shows up
    identically whether reached via an ad-hoc scope or a saved view."""
    from core.goals import GoalKind, create_goal
    from core.views import create_view

    area_id = _area_id(conn, "Career")
    goal_id = create_goal(conn, area_id, "Solo goal", GoalKind.OPEN_ENDED)
    client: TestClient = client_factory(today=TODAY)
    client.patch(f"/pinning/goal/{goal_id}", json={"pinned": True})

    view_id = create_view(conn, "Career view", area_ids=[area_id])
    via_view = client.get("/widgets/goal-progress", params={"view_id": view_id}).json()
    via_adhoc = client.get("/widgets/goal-progress", params={"area_id": area_id}).json()

    assert via_view["items"][0]["pinned"] is True
    assert via_adhoc["items"][0]["pinned"] is True


def test_set_pinned_on_unknown_entity_is_404(client_factory):
    client: TestClient = client_factory(today=TODAY)
    response = client.patch("/pinning/habit/999999", json={"pinned": True})
    assert response.status_code == 404


def test_set_pinned_on_unknown_kind_is_400(client_factory):
    client: TestClient = client_factory(today=TODAY)
    response = client.patch("/pinning/widget/1", json={"pinned": True})
    assert response.status_code == 400
