"""Deleting an Item from the web UI (ticket 75).

⚠️ The other half of the same refusal ticket 50 half-closed.
`api_routes/edit.py` refuses `PATCH item.status` and names **two**
functions — `complete_task` *or* `delete_item`. Only the first had a
route, so an Idea or a Note was a dead end on `Today`: it renders in the
`Anytime` list by design, correctly gets no completion control, and then
had neither of the two actions it is supposed to have instead.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.items import Kind, create_item
from core.sources import Source


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


class TestDeleteItem:
    def test_a_note_can_be_deleted(self, conn, client_factory):
        """The case that motivated the ticket: a Note the user could see
        and could not act on from any web surface."""
        item_id = create_item(conn, Kind.NOTE, "Bought a walking pad.", _area(conn), source=Source.SCRIPT)
        r = client_factory().delete(f"/items/{item_id}")
        assert r.status_code == 204, r.text
        row = conn.execute(
            "SELECT status, deleted_at FROM item WHERE id = ?", (item_id,)
        ).fetchone()
        assert row["status"] == "Deleted"
        assert row["deleted_at"] is not None

    def test_the_row_survives_the_delete(self, conn, client_factory):
        """⚠️ Soft-delete only (LVTM-0002). A hard `DELETE ... FROM item`
        would pass the status assertion above by deleting the row it
        checks, so this pins the row's continued existence separately —
        and that it leaves the `_live` view, which is what every read
        goes through."""
        item_id = create_item(conn, Kind.NOTE, "Bought a walking pad.", _area(conn), source=Source.SCRIPT)
        assert client_factory().delete(f"/items/{item_id}").status_code == 204
        assert conn.execute("SELECT COUNT(*) c FROM item WHERE id = ?", (item_id,)).fetchone()["c"] == 1
        assert (
            conn.execute("SELECT COUNT(*) c FROM item_live WHERE id = ?", (item_id,)).fetchone()["c"]
            == 0
        )

    def test_an_idea_can_be_deleted(self, conn, client_factory):
        item_id = create_item(conn, Kind.IDEA, "Maybe learn Spanish", _area(conn), source=Source.SCRIPT)
        assert client_factory().delete(f"/items/{item_id}").status_code == 204

    def test_a_task_can_be_deleted_too(self, conn, client_factory):
        """⚠️ Not restricted to the kinds that cannot be completed.
        "Captured by mistake" is not "finished", and completing a junk
        Task to clear it would book a heatmap Mark and XP for work never
        done (LVTM-0022)."""
        item_id = create_item(conn, Kind.TASK, "Typo task", _area(conn), date(2026, 9, 7), source=Source.SCRIPT)
        assert client_factory().delete(f"/items/{item_id}").status_code == 204
        assert (
            conn.execute("SELECT status FROM item WHERE id = ?", (item_id,)).fetchone()["status"]
            == "Deleted"
        )

    def test_a_done_task_can_be_deleted(self, conn, client_factory):
        """`delete_item` accepts any status. A finished Task that should
        never have existed is still removable."""
        item_id = create_item(conn, Kind.TASK, "Done thing", _area(conn), date(2026, 9, 7), source=Source.SCRIPT)
        client = client_factory(today=date(2026, 9, 7))
        assert client.post(f"/items/{item_id}/complete").status_code == 200
        assert client.delete(f"/items/{item_id}").status_code == 204

    def test_deleting_twice_is_refused_rather_than_silently_succeeding(self, conn, client_factory):
        """⚠️ A second delete must not answer 204 having written nothing —
        CLAUDE.md's rule that a false success is worse than a refusal.
        This is reachable in normal use: two taps on a slow Tailscale
        link, or a row the bot already deleted while the page held a
        stale list."""
        item_id = create_item(conn, Kind.NOTE, "Bought a walking pad.", _area(conn), source=Source.SCRIPT)
        client = client_factory()
        assert client.delete(f"/items/{item_id}").status_code == 204
        assert client.delete(f"/items/{item_id}").status_code == 400

    def test_a_missing_item_is_404_not_400(self, conn, client_factory):
        """⚠️ The two failures are distinguished on purpose. Collapsing
        the already-deleted case into 404 would report "never existed"
        for a row that plainly does."""
        r = client_factory().delete("/items/9999")
        assert r.status_code == 404
        assert "does not exist" in r.json()["detail"]

    def test_an_already_deleted_item_says_so(self, conn, client_factory):
        item_id = create_item(conn, Kind.NOTE, "Bought a walking pad.", _area(conn), source=Source.SCRIPT)
        client = client_factory()
        client.delete(f"/items/{item_id}")
        assert "already Deleted" in client.delete(f"/items/{item_id}").json()["detail"]

    def test_a_deleted_item_leaves_the_dateless_list(self, conn, client_factory):
        """The point of the whole feature, asserted end to end: the row
        the user was looking at in `Anytime` is gone from the widget that
        put it there."""
        item_id = create_item(conn, Kind.NOTE, "Bought a walking pad.", _area(conn), source=Source.SCRIPT)
        client = client_factory(today=date(2026, 9, 7))
        before = client.get("/widgets/filtered-list?all_areas=true&status=Open&window=dateless")
        assert item_id in [i["id"] for i in before.json()["items"]]
        assert client.delete(f"/items/{item_id}").status_code == 204
        after = client.get("/widgets/filtered-list?all_areas=true&status=Open&window=dateless")
        assert item_id not in [i["id"] for i in after.json()["items"]]
