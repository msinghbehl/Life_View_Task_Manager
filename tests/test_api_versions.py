"""The version-history trio -- `GET`/`POST .../versions`,
`PATCH .../versions/{id}` -- for both Allowance bounds and Habit
schedules. Closes `web/src/lib/versionsApi.ts`'s `versionApi` gap behind
`VersionManager`/`SupersedeSheet`/`CorrectSheet`."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from fastapi.testclient import TestClient

from core.allowances import AllowancePeriod, Direction, bound_versions_for, create_allowance
from core.habits import ScheduleKind, create_habit, schedule_versions_for
from core.units import Unit

TODAY = date(2024, 6, 15)


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


# ---------------------------------------------------------------------------
# Allowance bound versions
# ---------------------------------------------------------------------------


def _make_allowance(conn: sqlite3.Connection, bound: int = 5000) -> int:
    area_id = _area_id(conn, "Financial")
    return create_allowance(
        conn, area_id, "Takeout", Direction.CAP, AllowancePeriod.WEEK, Unit.USD, bound, TODAY
    )


def test_supersede_bound_lands_at_next_boundary(conn: sqlite3.Connection, client_factory):
    allowance_id = _make_allowance(conn, 5000)
    client: TestClient = client_factory(today=TODAY)

    response = client.post(
        f"/allowances/{allowance_id}/versions", json={"field": "bound", "value": "6000"}
    )
    assert response.status_code == 201
    assert response.json()["effective_from"] == (TODAY + timedelta(days=1)).isoformat()

    rows = bound_versions_for(conn, allowance_id)
    assert len(rows) == 2
    assert rows[0]["amount"] == 5000
    assert rows[1]["amount"] == 6000
    assert rows[1]["effective_from"] == (TODAY + timedelta(days=1)).isoformat()


def test_correct_bound_edits_in_place(conn: sqlite3.Connection, client_factory):
    allowance_id = _make_allowance(conn, 5000)
    client: TestClient = client_factory(today=TODAY)
    original = bound_versions_for(conn, allowance_id)[0]

    response = client.patch(
        f"/allowances/{allowance_id}/versions/{original['id']}",
        json={"version_id": original["id"], "value": "4000"},
    )
    assert response.status_code == 200
    assert response.json() == {"ok": True}

    rows = bound_versions_for(conn, allowance_id)
    assert len(rows) == 1  # edited in place -- no new row
    assert rows[0]["id"] == original["id"]
    assert rows[0]["amount"] == 4000
    assert rows[0]["effective_from"] == original["effective_from"]


def test_allowance_version_history_reflects_supersede_and_correct(
    conn: sqlite3.Connection, client_factory
):
    allowance_id = _make_allowance(conn, 5000)
    client: TestClient = client_factory(today=TODAY)

    client.post(f"/allowances/{allowance_id}/versions", json={"field": "bound", "value": "6000"})
    original_id = bound_versions_for(conn, allowance_id)[0]["id"]
    client.patch(
        f"/allowances/{allowance_id}/versions/{original_id}",
        json={"version_id": original_id, "value": "4000"},
    )

    response = client.get(f"/allowances/{allowance_id}/versions")
    assert response.status_code == 200
    history = response.json()
    assert len(history) == 2
    assert history[0]["value"] == "4000"  # corrected in place
    assert history[0]["current"] is True  # in force as of TODAY
    assert history[1]["value"] == "6000"
    assert history[1]["current"] is False  # not effective until tomorrow


def test_correct_bound_version_id_mismatch_is_400(conn: sqlite3.Connection, client_factory):
    allowance_id = _make_allowance(conn, 5000)
    client: TestClient = client_factory(today=TODAY)
    original = bound_versions_for(conn, allowance_id)[0]

    response = client.patch(
        f"/allowances/{allowance_id}/versions/{original['id']}",
        json={"version_id": original["id"] + 999, "value": "4000"},
    )
    assert response.status_code == 400


def test_allowance_versions_unknown_id_is_404(conn: sqlite3.Connection, client_factory):
    client: TestClient = client_factory(today=TODAY)
    response = client.get("/allowances/999999/versions")
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Habit schedule versions
# ---------------------------------------------------------------------------


def _make_weekday_habit(conn: sqlite3.Connection) -> int:
    area_id = _area_id(conn, "Fitness")
    return create_habit(
        conn, area_id, "Walk/Run", ScheduleKind.WEEKDAY_SET, TODAY, weekdays=[0, 2, 4]
    )


def _make_n_per_week_habit(conn: sqlite3.Connection) -> int:
    area_id = _area_id(conn, "Fitness")
    return create_habit(
        conn, area_id, "Gym", ScheduleKind.N_PER_WEEK, TODAY, n_per_week=3
    )


def test_supersede_weekday_schedule_lands_next_day(conn: sqlite3.Connection, client_factory):
    habit_id = _make_weekday_habit(conn)
    client: TestClient = client_factory(today=TODAY)

    response = client.post(
        f"/habits/{habit_id}/versions", json={"field": "schedule", "value": "1,3,5"}
    )
    assert response.status_code == 201
    assert response.json()["effective_from"] == (TODAY + timedelta(days=1)).isoformat()

    rows = schedule_versions_for(conn, habit_id)
    assert len(rows) == 2
    assert rows[1]["weekdays"] == "1,3,5"


def test_correct_n_per_week_schedule_edits_in_place(conn: sqlite3.Connection, client_factory):
    habit_id = _make_n_per_week_habit(conn)
    client: TestClient = client_factory(today=TODAY)
    original = schedule_versions_for(conn, habit_id)[0]

    response = client.patch(
        f"/habits/{habit_id}/versions/{original['id']}",
        json={"version_id": original["id"], "value": "5"},
    )
    assert response.status_code == 200
    assert response.json() == {"ok": True}

    rows = schedule_versions_for(conn, habit_id)
    assert len(rows) == 1
    assert rows[0]["n_per_week"] == 5
    assert rows[0]["effective_from"] == original["effective_from"]


def test_habit_version_history_reflects_supersede_and_correct(
    conn: sqlite3.Connection, client_factory
):
    habit_id = _make_n_per_week_habit(conn)
    client: TestClient = client_factory(today=TODAY)

    client.post(f"/habits/{habit_id}/versions", json={"field": "schedule", "value": "4"})
    original_id = schedule_versions_for(conn, habit_id)[0]["id"]
    client.patch(
        f"/habits/{habit_id}/versions/{original_id}",
        json={"version_id": original_id, "value": "2"},
    )

    response = client.get(f"/habits/{habit_id}/versions")
    assert response.status_code == 200
    history = response.json()
    assert len(history) == 2
    assert history[0]["value"] == "2"  # corrected in place
    assert history[0]["current"] is True
    assert history[1]["value"] == "4"
    assert history[1]["current"] is False


def test_supersede_wrong_field_for_kind_is_400(conn: sqlite3.Connection, client_factory):
    """A Habit's only versioned field is `schedule`, an Allowance's only
    versioned field is `bound` -- there is no `field` ambiguity to
    resolve once the kind is known from the URL, so the one legal value
    per kind is enforced rather than silently ignored."""
    habit_id = _make_weekday_habit(conn)
    client: TestClient = client_factory(today=TODAY)

    response = client.post(
        f"/habits/{habit_id}/versions", json={"field": "bound", "value": "3"}
    )
    assert response.status_code == 400
    assert len(schedule_versions_for(conn, habit_id)) == 1


def test_supersede_invalid_weekday_value_is_400(conn: sqlite3.Connection, client_factory):
    habit_id = _make_weekday_habit(conn)
    client: TestClient = client_factory(today=TODAY)

    response = client.post(
        f"/habits/{habit_id}/versions", json={"field": "schedule", "value": "not-a-weekday"}
    )
    assert response.status_code == 400
    assert len(schedule_versions_for(conn, habit_id)) == 1
