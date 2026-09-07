"""Manual inbox triage — Keep and Dismiss (ticket 49).

⚠️ The Inbox previously offered only Retry, which 501s on the API
process because re-classification needs an OpenRouter call that only
`bot.py` makes. The one action available was therefore the one action
that could not work.

Both routes here need no model call: the user has already decided what
the thing is, which is what makes manual triage possible on the API at
all (LVTM-0009 — a person sorting their own inbox is configuring).
"""
from __future__ import annotations

import sqlite3

from core.unclassified import hold_unclassified, list_live_unclassified


def _held(conn: sqlite3.Connection, text: str = "Bought a walking pad today.") -> int:
    return hold_unclassified(conn, text, "classified with no operations")


class TestKeep:
    def test_keep_files_an_item_and_resolves_the_row(self, conn, client_factory):
        held = _held(conn)
        client = client_factory()
        r = client.post(f"/unclassified/{held}/keep", json={"kind": "Note", "body": "Bought a walking pad"})
        assert r.status_code == 200, r.text
        item_id = r.json()["item_id"]

        row = conn.execute("SELECT kind, body, status FROM item WHERE id = ?", (item_id,)).fetchone()
        assert (row["kind"], row["body"], row["status"]) == ("Note", "Bought a walking pad", "Open")
        assert list_live_unclassified(conn) == []

    def test_the_original_raw_text_is_preserved(self, conn, client_factory):
        """⚠️ Editing the body must not rewrite what was actually sent.
        The held row is a record; making the past look like it parsed
        would destroy the only evidence of what the classifier saw."""
        held = _held(conn, "Bought a walkign pad todya.")
        client_factory().post(
            f"/unclassified/{held}/keep", json={"kind": "Note", "body": "Bought a walking pad"}
        )
        raw = conn.execute("SELECT raw_text, resolved_via FROM unclassified WHERE id = ?", (held,)).fetchone()
        assert raw["raw_text"] == "Bought a walkign pad todya."
        assert raw["resolved_via"] == "sorted_manually"

    def test_an_unknown_kind_is_refused_and_nothing_is_written(self, conn, client_factory):
        held = _held(conn)
        before = conn.execute("SELECT COUNT(*) c FROM item").fetchone()["c"]
        r = client_factory().post(f"/unclassified/{held}/keep", json={"kind": "Sandwich", "body": "x"})
        assert r.status_code == 400
        assert conn.execute("SELECT COUNT(*) c FROM item").fetchone()["c"] == before
        assert len(list_live_unclassified(conn)) == 1, "a refused keep must leave the row held"

    def test_an_empty_body_is_refused(self, conn, client_factory):
        held = _held(conn)
        r = client_factory().post(f"/unclassified/{held}/keep", json={"kind": "Note", "body": "   "})
        assert r.status_code == 400
        assert len(list_live_unclassified(conn)) == 1


class TestDismiss:
    def test_dismiss_resolves_without_writing_anything(self, conn, client_factory):
        held = _held(conn, "Okay.")
        before = conn.execute("SELECT COUNT(*) c FROM item").fetchone()["c"]
        r = client_factory().post(f"/unclassified/{held}/dismiss")
        assert r.status_code == 200, r.text
        assert conn.execute("SELECT COUNT(*) c FROM item").fetchone()["c"] == before
        assert list_live_unclassified(conn) == []

    def test_dismiss_keeps_the_row_rather_than_deleting_it(self, conn, client_factory):
        """LVTM-0002: nothing is hard-deleted. The record of what was sent
        survives being triaged away."""
        held = _held(conn, "Okay.")
        client_factory().post(f"/unclassified/{held}/dismiss")
        row = conn.execute("SELECT raw_text, resolved_via FROM unclassified WHERE id = ?", (held,)).fetchone()
        assert row["raw_text"] == "Okay."
        assert row["resolved_via"] == "sorted_manually"

    def test_a_missing_row_is_404_not_a_crash(self, conn, client_factory):
        assert client_factory().post("/unclassified/9999/dismiss").status_code == 404
