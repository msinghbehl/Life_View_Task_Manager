"""Completing a Task from the web UI (ticket 50).

⚠️ `Today` listed Tasks due today and offered no way to finish one.
`api_routes/edit.py` had always refused `PATCH item.status` and pointed
at `core.items.complete_task` — but nothing exposed it, so the refusal
named a route that did not exist.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.items import Kind, create_item
from core.sources import Source


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


class TestCompleteTask:
    def test_a_due_task_closes_and_is_stamped(self, conn, client_factory):
        item_id = create_item(conn, Kind.TASK, "Buy a walking pad", _area(conn), date(2026, 9, 7), source=Source.SCRIPT)
        r = client_factory(today=date(2026, 9, 7)).post(f"/items/{item_id}/complete")
        assert r.status_code == 200, r.text
        row = conn.execute("SELECT status, completed_on FROM item WHERE id = ?", (item_id,)).fetchone()
        assert row["status"] == "Done"
        assert row["completed_on"] == "2026-09-07"

    def test_completing_twice_is_refused_rather_than_silently_ok(self, conn, client_factory):
        """⚠️ A second completion must not answer `{"ok": true}` having
        written nothing — CLAUDE.md's own rule that a false success is
        worse than a refusal."""
        item_id = create_item(conn, Kind.TASK, "Buy a walking pad", _area(conn), date(2026, 9, 7), source=Source.SCRIPT)
        client = client_factory(today=date(2026, 9, 7))
        assert client.post(f"/items/{item_id}/complete").status_code == 200
        assert client.post(f"/items/{item_id}/complete").status_code == 400

    def test_a_note_cannot_be_completed(self, conn, client_factory):
        """Ideas and Notes never reach Done — they are promoted or
        deleted. The route lets `core`'s refusal through rather than
        softening it: a Note carrying a status nothing reads would be a
        lie in the data."""
        item_id = create_item(conn, Kind.NOTE, "Bought a walking pad.", _area(conn), source=Source.SCRIPT)
        r = client_factory(today=date(2026, 9, 7)).post(f"/items/{item_id}/complete")
        assert r.status_code == 400
        assert conn.execute("SELECT status FROM item WHERE id = ?", (item_id,)).fetchone()["status"] == "Open"

    def test_a_missing_item_is_404(self, conn, client_factory):
        assert client_factory().post("/items/9999/complete").status_code == 404

    def test_a_dateless_task_still_completes(self, conn, client_factory):
        """It earns no XP and marks no heatmap day (LVTM-0013), but it is
        still a Task you finished and must be closable."""
        item_id = create_item(conn, Kind.TASK, "Someday thing", _area(conn), source=Source.SCRIPT)
        assert client_factory(today=date(2026, 9, 7)).post(f"/items/{item_id}/complete").status_code == 200
        assert conn.execute("SELECT status FROM item WHERE id = ?", (item_id,)).fetchone()["status"] == "Done"
