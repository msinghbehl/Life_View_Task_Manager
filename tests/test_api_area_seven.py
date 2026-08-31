"""⚠️ The Area #7 test -- "the reason the grammar exists" (ticket 27).

Create a brand-new Area via `core.areas.create_area` and nothing else --
no Habits, Allowances, Goals or Items tagged to it. Every one of the nine
widget endpoints, scoped to that Area, must respond 200 with a coherent
empty-state body: never a 500, never `null`/`undefined`-shaped garbage,
and -- the whole point -- with **zero configuration writes** anywhere in
the database. A stored widget list would mean a new Area needs a setup
chore; this proves it needs none.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi.testclient import TestClient

from core.areas import create_area

TODAY = date(2024, 6, 15)


def _all_table_row_counts(conn: sqlite3.Connection) -> dict[str, int]:
    tables = [
        row["name"]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    ]
    return {t: conn.execute(f"SELECT COUNT(*) AS n FROM {t}").fetchone()["n"] for t in tables}


def test_every_widget_endpoint_responds_sanely_for_a_fresh_area_with_zero_writes(
    conn: sqlite3.Connection, client_factory
):
    area_id = create_area(conn, "Woodworking", "A brand-new, user-invented Area.")

    before = _all_table_row_counts(conn)

    client: TestClient = client_factory(today=TODAY)

    responses = []

    # FilteredList
    responses.append(client.get("/widgets/filtered-list", params={"area_id": area_id}))
    # RemainingGauge
    responses.append(client.get("/widgets/remaining-gauge", params={"area_id": area_id}))
    # StreakPanel -- both entity kinds, still one widget type
    responses.append(
        client.get(
            "/widgets/streak-panel", params={"area_id": area_id, "entity_kind": "habit"}
        )
    )
    responses.append(
        client.get(
            "/widgets/streak-panel", params={"area_id": area_id, "entity_kind": "allowance"}
        )
    )
    # GoalProgress
    responses.append(client.get("/widgets/goal-progress", params={"area_id": area_id}))
    # MeasureChart
    responses.append(client.get("/widgets/measure-chart", params={"area_id": area_id}))
    # Heatmap
    responses.append(
        client.get(
            "/widgets/heatmap",
            params={"area_id": area_id, "since": "2024-06-01", "until": "2024-06-15"},
        )
    )
    # ProgressionBadge
    responses.append(client.get("/widgets/progression-badge", params={"area_id": area_id}))
    # QueueCount
    responses.append(client.get("/widgets/queue-count", params={"area_id": area_id}))
    # AreaShare
    responses.append(
        client.get(
            "/widgets/area-share",
            params={"area_id": area_id, "since": "2024-06-01", "until": "2024-06-15"},
        )
    )

    for response in responses:
        assert response.status_code == 200, response.text
        body = response.json()
        assert body is not None
        assert body != {}

    after = _all_table_row_counts(conn)
    assert before == after, "the Area #7 request performed a configuration write somewhere"


def test_filtered_list_for_fresh_area_is_empty_and_correct_not_complete(
    conn: sqlite3.Connection, client_factory
):
    """A brand-new Area has genuinely nothing tagged to it yet -- that is
    neutral, not a "drained queue" win (the two must never be conflated)."""
    area_id = create_area(conn, "Pottery", "Also brand new.")
    client: TestClient = client_factory(today=TODAY)

    response = client.get("/widgets/filtered-list", params={"area_id": area_id, "status": "Open"})
    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["empty"]["reason"] == "empty-and-correct"


def test_remaining_gauge_and_streak_panel_and_goal_progress_are_empty_lists_not_errors(
    conn: sqlite3.Connection, client_factory
):
    area_id = create_area(conn, "Ceramics", "Also brand new.")
    client: TestClient = client_factory(today=TODAY)

    for path, params in (
        ("/widgets/remaining-gauge", {"area_id": area_id}),
        ("/widgets/streak-panel", {"area_id": area_id, "entity_kind": "habit"}),
        ("/widgets/goal-progress", {"area_id": area_id}),
        ("/widgets/measure-chart", {"area_id": area_id}),
    ):
        response = client.get(path, params=params)
        assert response.status_code == 200
        body = response.json()
        assert body["items"] == []
        assert body["empty"]["reason"] == "empty-and-correct"
