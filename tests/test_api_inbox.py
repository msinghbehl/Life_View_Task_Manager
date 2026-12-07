"""`GET /unclassified` and `POST /unclassified/{id}/retry`
(`api_routes/inbox.py`) -- the Inbox queue.

⚠️ Retry is a deliberate, documented `501` (see `api_routes/inbox.py`'s
module docstring) rather than a real classifier call -- this API process
makes no model calls today. These tests cover that honest failure, not
a fake success."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi.testclient import TestClient

from core.unclassified import hold_unclassified, mark_resolved

TODAY = date(2026, 6, 15)


def test_list_returns_live_rows_oldest_first(conn: sqlite3.Connection, client_factory):
    first_id = hold_unclassified(conn, "gym 3 sets", "model unreachable")
    second_id = hold_unclassified(conn, "spent 40 on lunch", "invalid JSON")

    client: TestClient = client_factory(today=TODAY)
    rows = client.get("/unclassified").json()
    assert [r["id"] for r in rows] == [first_id, second_id]
    assert rows[0]["raw_text"] == "gym 3 sets"
    assert "captured_at" in rows[0]


def test_list_excludes_resolved_rows(conn: sqlite3.Connection, client_factory):
    resolved_id = hold_unclassified(conn, "resolved already")
    mark_resolved(conn, resolved_id, via="sorted_manually")
    live_id = hold_unclassified(conn, "still stuck")

    client: TestClient = client_factory(today=TODAY)
    ids = {r["id"] for r in client.get("/unclassified").json()}
    assert ids == {live_id}


def test_retry_returns_an_honest_501_not_a_fake_success(
    conn: sqlite3.Connection, client_factory
):
    unclassified_id = hold_unclassified(conn, "gym 3 sets")
    client: TestClient = client_factory(today=TODAY)

    response = client.post(f"/unclassified/{unclassified_id}/retry")
    assert response.status_code == 501
    # The row must be left exactly as it was -- no silent partial state
    # change on a route that admits it did nothing.
    row = conn.execute(
        "SELECT * FROM unclassified WHERE id = ?", (unclassified_id,)
    ).fetchone()
    assert row["resolved_at"] is None


def test_retry_on_an_unknown_id_is_404_not_501(conn: sqlite3.Connection, client_factory):
    client: TestClient = client_factory(today=TODAY)
    response = client.post("/unclassified/999999/retry")
    assert response.status_code == 404
