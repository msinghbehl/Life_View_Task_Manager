"""`GET /coaching-notes` (`api_routes/coaching.py`) -- the cross-period
archive, closing the gap `core.coaching_note`'s per-period-only reads
left (`economyApi.ts::coachingApi.archive`)."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi.testclient import TestClient

from core.coaching_note import store_coaching_note

TODAY = date(2026, 6, 15)


def test_empty_archive_is_an_empty_list(conn: sqlite3.Connection, client_factory):
    client: TestClient = client_factory(today=TODAY)
    assert client.get("/coaching-notes").json() == []


def test_multiple_notes_for_one_period_mark_exactly_one_current(
    conn: sqlite3.Connection, client_factory
):
    store_coaching_note(conn, "2026-05", "First draft for May")
    store_coaching_note(conn, "2026-05", "Repaired draft for May")

    client: TestClient = client_factory(today=TODAY)
    rows = [r for r in client.get("/coaching-notes").json() if r["period_key"] == "2026-05"]
    assert len(rows) == 2
    current_rows = [r for r in rows if r["current"]]
    assert len(current_rows) == 1
    assert current_rows[0]["body"] == "Repaired draft for May"


def test_archive_spans_every_period_newest_first(conn: sqlite3.Connection, client_factory):
    store_coaching_note(conn, "2026-04", "April note")
    store_coaching_note(conn, "2026-05", "May note")

    client: TestClient = client_factory(today=TODAY)
    rows = client.get("/coaching-notes").json()
    period_keys = [r["period_key"] for r in rows]
    assert set(period_keys) == {"2026-04", "2026-05"}
    # Newest-created row (May, inserted second) sorts first.
    assert period_keys[0] == "2026-05"
    assert all(r["current"] for r in rows)  # one note each -- both current
