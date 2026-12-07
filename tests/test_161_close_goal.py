"""Ticket 161: closing a dated Goal as Achieved or Missed
(`api_routes/goal_close.py`, `core.goals.mark_achieved`/`mark_missed`)."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest
from fastapi.testclient import TestClient

from core.goals import GoalKind, create_goal, get_goal, mark_achieved, mark_missed

TODAY = date(2026, 11, 30)
DUE = date(2026, 12, 10)


def _area_id(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


def _dated(conn: sqlite3.Connection, target: date = DUE) -> int:
    return create_goal(conn, _area_id(conn), "Run a race", GoalKind.DATED, target_date=target)


def _open_ended(conn: sqlite3.Connection) -> int:
    return create_goal(conn, _area_id(conn), "Read more", GoalKind.OPEN_ENDED)


def _cols(conn: sqlite3.Connection, goal_id: int) -> tuple[str | None, str | None]:
    row = get_goal(conn, goal_id)
    return row["achieved_at"], row["missed_at"]


def _client(client_factory) -> TestClient:
    return client_factory(today=TODAY)


def test_achieved_writes_achieved_at_only(conn, client_factory):
    goal_id = _dated(conn)
    r = _client(client_factory).post(f"/goals/{goal_id}/achieved")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "status": "achieved"}
    assert _cols(conn, goal_id) == ("2026-11-30", None)


def test_missed_writes_missed_at_only(conn, client_factory):
    goal_id = _dated(conn)
    r = _client(client_factory).post(f"/goals/{goal_id}/missed")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "status": "missed"}
    assert _cols(conn, goal_id) == (None, "2026-11-30")


@pytest.mark.parametrize("first", ["achieved", "missed"])
@pytest.mark.parametrize("second", ["achieved", "missed"])
def test_a_second_close_is_409_and_writes_nothing(conn, client_factory, first, second):
    goal_id = _dated(conn)
    client = _client(client_factory)
    assert client.post(f"/goals/{goal_id}/{first}").status_code == 200
    before = _cols(conn, goal_id)
    r = client.post(f"/goals/{goal_id}/{second}")
    assert r.status_code == 409
    assert "already marked" in r.json()["detail"]
    assert _cols(conn, goal_id) == before


@pytest.mark.parametrize("route", ["achieved", "missed"])
def test_an_open_ended_goal_is_409_through_the_route(conn, client_factory, route):
    goal_id = _open_ended(conn)
    r = _client(client_factory).post(f"/goals/{goal_id}/{route}")
    assert r.status_code == 409
    assert "open-ended" in r.json()["detail"]
    assert _cols(conn, goal_id) == (None, None)


@pytest.mark.parametrize("close", [mark_achieved, mark_missed])
def test_core_refuses_an_open_ended_goal_directly(conn, close):
    goal_id = _open_ended(conn)
    with pytest.raises(ValueError, match="open-ended"):
        close(conn, goal_id, TODAY)
    assert _cols(conn, goal_id) == (None, None)


@pytest.mark.parametrize("route", ["achieved", "missed"])
def test_unknown_and_deleted_goals_are_404(conn, client_factory, route):
    client = _client(client_factory)
    assert client.post(f"/goals/9999/{route}").status_code == 404
    goal_id = _dated(conn)
    conn.execute("UPDATE goal SET deleted_at = '2026-11-01T00:00:00Z' WHERE id = ?", (goal_id,))
    conn.commit()
    assert client.post(f"/goals/{goal_id}/{route}").status_code == 404
    assert _cols(conn, goal_id) == (None, None)


@pytest.mark.parametrize("route", ["achieved", "missed"])
def test_a_body_field_is_422(conn, client_factory, route):
    goal_id = _dated(conn)
    r = _client(client_factory).post(f"/goals/{goal_id}/{route}", json={"today": "2020-01-01"})
    assert r.status_code == 422
    assert _cols(conn, goal_id) == (None, None)


def _month(client_factory, month: str) -> dict:
    """Read the months from a later "today", so the window can reach the target date."""
    later = client_factory(today=date(2026, 12, 31))
    params = {"since": "2026-11-01", "until": "2026-12-31"}
    return next(m for m in later.get("/economy/monthly", params=params).json()["months"] if m["month"] == month)


def test_achieved_earns_xp_on_the_day_it_is_closed(conn, client_factory):
    goal_id = _dated(conn)
    _client(client_factory).post(f"/goals/{goal_id}/achieved")
    assert _month(client_factory, "2026-11")["growth_xp"] > 0
    assert _month(client_factory, "2026-12")["growth_xp"] == 0


def test_an_early_missed_forgone_is_dated_at_target_date_not_today(conn, client_factory):
    goal_id = _dated(conn)
    _client(client_factory).post(f"/goals/{goal_id}/missed")
    assert _month(client_factory, "2026-12")["forgone_xp"] > 0
    assert _month(client_factory, "2026-11")["forgone_xp"] == 0
    assert _month(client_factory, "2026-11")["growth_xp"] == 0


def test_goal_progress_carries_the_target_date_and_the_day_it_was_closed(conn, client_factory):
    goal_id = _dated(conn)
    client = _client(client_factory)

    def item() -> dict:
        items = client.get("/widgets/goal-progress", params={"all_areas": "true"}).json()["items"]
        return next(i for i in items if i["goal_id"] == goal_id)

    assert (item()["status"], item()["target_date"], item()["closed_on"]) == ("active", "2026-12-10", None)
    client.post(f"/goals/{goal_id}/missed")
    assert (item()["status"], item()["closed_on"]) == ("missed", "2026-11-30")
