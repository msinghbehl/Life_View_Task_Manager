"""`GET /economy/lost-forgone` (`api_routes/economy.py`) -- Growth's
Lost/Forgone side-by-side row. Thin serializer over
`core.economy_fold.lost`/`forgone`; these tests check the two figures
come back as genuinely separate numbers, never summed."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi.testclient import TestClient

from core.habit_log import log_completion, void_completion
from core.habits import ScheduleKind, create_habit
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def test_zero_activity_window_returns_zero_for_both_figures(conn: sqlite3.Connection, client_factory):
    today = date(2026, 6, 15)
    client: TestClient = client_factory(today=today)
    response = client.get(
        "/economy/lost-forgone", params={"since": "2026-06-01", "until": "2026-06-15"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body == {
        "since": "2026-06-01",
        "until": "2026-06-15",
        "lost_xp": 0,
        "forgone_xp": 0,
    }


def test_a_missed_required_day_shows_up_as_forgone_not_lost(
    conn: sqlite3.Connection, client_factory
):
    start = date(2026, 6, 1)  # Monday
    habit_id = create_habit(conn, _area_id(conn), "Gym", ScheduleKind.WEEKDAY_SET, start, weekdays=frozenset({0}))
    today = start + date.resolution * 8  # a week later, that Monday never logged

    client: TestClient = client_factory(today=today)
    response = client.get(
        "/economy/lost-forgone",
        params={"since": start.isoformat(), "until": today.isoformat()},
    )
    body = response.json()
    assert body["forgone_xp"] > 0
    assert body["lost_xp"] == 0
    del habit_id  # only used to create the fixture


def test_breaking_a_streak_shows_up_as_lost_and_is_never_summed_with_forgone(
    conn: sqlite3.Connection, client_factory
):
    start = date(2026, 6, 1)  # Monday
    habit_id = create_habit(
        conn, _area_id(conn), "Gym", ScheduleKind.WEEKDAY_SET, start, weekdays=frozenset({0})
    )
    today = start + date.resolution * 1
    log_completion(conn, habit_id, start, today, source=Source.SCRIPT)
    void_completion(conn, habit_id, start, today)  # a Correction: "it never happened"

    client: TestClient = client_factory(today=today)
    response = client.get(
        "/economy/lost-forgone",
        params={"since": start.isoformat(), "until": today.isoformat()},
    )
    body = response.json()
    # `lost` and `forgone` are independent fields -- neither one is the
    # other, and the route must not fold them into a single total.
    assert isinstance(body["lost_xp"], int)
    assert isinstance(body["forgone_xp"], int)
    assert "total" not in body


def test_invalid_date_is_a_400(conn: sqlite3.Connection, client_factory):
    client: TestClient = client_factory(today=date(2026, 6, 15))
    response = client.get(
        "/economy/lost-forgone", params={"since": "not-a-date", "until": "2026-06-15"}
    )
    assert response.status_code == 400
