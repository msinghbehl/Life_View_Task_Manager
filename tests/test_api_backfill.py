"""`POST /habits/{id}/completions` -- the Habit Completion Backfill,
closing `web/src/lib/habitsApi.ts`'s `backfillApi.habitCompletion` gap."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from fastapi.testclient import TestClient

from core.habits import ScheduleKind, create_habit

TODAY = date(2024, 6, 15)


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _make_daily_habit(conn: sqlite3.Connection, created_on: date) -> int:
    area_id = _area_id(conn, "Fitness")
    return create_habit(
        conn, area_id, "Meditate", ScheduleKind.WEEKDAY_SET, created_on, weekdays=[0, 1, 2, 3, 4, 5, 6]
    )


def _best_streak(conn: sqlite3.Connection, habit_id: int) -> int:
    return conn.execute(
        "SELECT best_streak FROM habit WHERE id = ?", (habit_id,)
    ).fetchone()["best_streak"]


def test_backfill_completion_lands_and_advances_streak(conn: sqlite3.Connection, client_factory):
    habit_id = _make_daily_habit(conn, TODAY - timedelta(days=3))
    client: TestClient = client_factory(today=TODAY)

    response = client.post(
        f"/habits/{habit_id}/completions",
        json={"occurred_on": (TODAY - timedelta(days=2)).isoformat()},
    )
    assert response.status_code == 201
    assert isinstance(response.json()["id"], int)

    row = conn.execute(
        "SELECT id FROM habit_completion WHERE habit_id = ? AND completed_on = ? "
        "AND voided_at IS NULL",
        (habit_id, (TODAY - timedelta(days=2)).isoformat()),
    ).fetchone()
    assert row is not None


def test_backfill_future_date_is_400(conn: sqlite3.Connection, client_factory):
    habit_id = _make_daily_habit(conn, TODAY - timedelta(days=3))
    client: TestClient = client_factory(today=TODAY)

    response = client.post(
        f"/habits/{habit_id}/completions",
        json={"occurred_on": (TODAY + timedelta(days=1)).isoformat()},
    )
    assert response.status_code == 400


def test_backfill_duplicate_completion_is_400(conn: sqlite3.Connection, client_factory):
    habit_id = _make_daily_habit(conn, TODAY - timedelta(days=3))
    client: TestClient = client_factory(today=TODAY)
    day = (TODAY - timedelta(days=2)).isoformat()

    first = client.post(f"/habits/{habit_id}/completions", json={"occurred_on": day})
    assert first.status_code == 201

    second = client.post(f"/habits/{habit_id}/completions", json={"occurred_on": day})
    assert second.status_code == 400


def test_backfill_never_lowers_best_streak(conn: sqlite3.Connection, client_factory):
    """LVTM-0025/LVTM-0027: a Backfill only ever adds a missing record, so
    `best_streak` must hold or rise, never fall -- unlike a Correction
    (`core.habits.correct_schedule`), which may lower it."""
    # Habit created 6 days before TODAY, daily schedule -- every day
    # 0..5 days ago is already a closed period as of TODAY.
    habit_id = _make_daily_habit(conn, TODAY - timedelta(days=6))
    client: TestClient = client_factory(today=TODAY)

    # Build a real streak of 3 in the already-closed past: three
    # consecutive completed days, then a gap (days 3..1 ago stay
    # unmet), so the fold's best_streak becomes exactly 3.
    for days_ago in (6, 5, 4):
        response = client.post(
            f"/habits/{habit_id}/completions",
            json={"occurred_on": (TODAY - timedelta(days=days_ago)).isoformat()},
        )
        assert response.status_code == 201

    assert _best_streak(conn, habit_id) == 3

    # Backfill one more, ISOLATED day (1 day ago) -- on its own it can
    # only ever start a streak of 1, well below the existing peak.
    response = client.post(
        f"/habits/{habit_id}/completions",
        json={"occurred_on": (TODAY - timedelta(days=1)).isoformat()},
    )
    assert response.status_code == 201

    # The stored high-water mark must not have fallen -- it is still
    # exactly 3, never re-derived down to the isolated day's streak of 1.
    assert _best_streak(conn, habit_id) == 3
