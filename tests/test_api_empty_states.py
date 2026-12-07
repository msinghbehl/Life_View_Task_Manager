"""The four empty-state shapes (ticket 27) -- reachable and
distinguishable in the response body.

`unreachable` is deliberately not tested here as a response *body*: per
`api_routes/empty_state.py`'s own documented reasoning, it is a
client-side inference from a failed `fetch`/timeout, never a JSON shape
this process can send (there is no request for it to see). `/health`'s
mere existence is what phase 7 polls for that inference -- tested below
as "the one endpoint this API offers for it."
"""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi.testclient import TestClient

from core.areas import create_area
from core.items import Kind, complete_task, create_item
from core.sources import Source

TODAY = date(2024, 6, 15)


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def test_health_endpoint_exists_for_phase_7_to_poll(client_factory):
    client: TestClient = client_factory()
    response = client.get("/health")
    assert response.status_code == 200


def test_empty_and_correct_for_a_fresh_area(conn: sqlite3.Connection, client_factory):
    area_id = create_area(conn, "Brand New", "Nothing tagged to it yet.")
    client: TestClient = client_factory(today=TODAY)
    response = client.get("/widgets/filtered-list", params={"area_id": area_id, "status": "Open"})
    body = response.json()
    assert body["empty"]["reason"] == "empty-and-correct"


def test_empty_and_complete_for_a_drained_queue(conn: sqlite3.Connection, client_factory):
    """A drained queue -- everything that was ever Open in this scope is
    now Done -- is a WIN, never `empty-and-correct` (the ticket's own
    named highest-risk conflation)."""
    area_id = _area_id(conn, "Personal")
    item_id = create_item(conn, Kind.TASK, "Renew passport", area_id, source=Source.SCRIPT)
    complete_task(conn, item_id, completed_on=TODAY)

    client: TestClient = client_factory(today=TODAY)
    response = client.get("/widgets/filtered-list", params={"area_id": area_id, "status": "Open"})
    body = response.json()
    assert body["items"] == []
    assert body["empty"]["reason"] == "empty-and-complete"


def test_empty_and_correct_when_status_filter_is_not_open(
    conn: sqlite3.Connection, client_factory
):
    """A non-Open status filter matching nothing is neutral, never framed
    as a win -- there is no "queue" reading of `status=Done`."""
    area_id = _area_id(conn, "Work")
    create_item(conn, Kind.TASK, "Ship the report", area_id, source=Source.SCRIPT)  # stays Open

    client: TestClient = client_factory(today=TODAY)
    response = client.get("/widgets/filtered-list", params={"area_id": area_id, "status": "Done"})
    body = response.json()
    assert body["items"] == []
    assert body["empty"]["reason"] == "empty-and-correct"


def test_empty_and_broken_for_an_unresolvable_saved_view(client_factory):
    """A `view_id` naming a saved view that never existed is a genuine
    fetch failure -- distinct from "this Area has nothing in it" -- and
    carries a Fix action."""
    client: TestClient = client_factory(today=TODAY)
    response = client.get("/widgets/filtered-list", params={"view_id": 999_999})
    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["empty"]["reason"] == "empty-and-broken"
    assert "fix_action" in body["empty"]


def test_empty_and_broken_for_a_deleted_saved_view(conn: sqlite3.Connection, client_factory):
    from core.views import create_view, delete_view

    view_id = create_view(conn, "Temporary")
    delete_view(conn, view_id)

    client: TestClient = client_factory(today=TODAY)
    response = client.get("/widgets/remaining-gauge", params={"view_id": view_id})
    assert response.status_code == 200
    body = response.json()
    assert body["empty"]["reason"] == "empty-and-broken"


def test_queue_count_drained_is_empty_and_complete(client_factory):
    client: TestClient = client_factory(today=TODAY)
    response = client.get("/widgets/queue-count")
    body = response.json()
    assert body["count"] == 0
    assert body["empty"]["reason"] == "empty-and-complete"


def test_the_three_reasons_are_distinguishable_string_values(
    conn: sqlite3.Connection, client_factory
):
    area_id = create_area(conn, "Yet Another", "Fresh.")
    client: TestClient = client_factory(today=TODAY)

    correct = client.get(
        "/widgets/filtered-list", params={"area_id": area_id, "status": "Open"}
    ).json()["empty"]["reason"]
    broken = client.get("/widgets/filtered-list", params={"view_id": 999_999}).json()["empty"][
        "reason"
    ]
    queue_id = _area_id(conn, "Leisure")
    item_id = create_item(conn, Kind.TASK, "Read a book", queue_id, source=Source.SCRIPT)
    complete_task(conn, item_id, completed_on=TODAY)
    complete = client.get(
        "/widgets/filtered-list", params={"area_id": queue_id, "status": "Open"}
    ).json()["empty"]["reason"]

    assert {correct, broken, complete} == {
        "empty-and-correct",
        "empty-and-broken",
        "empty-and-complete",
    }
