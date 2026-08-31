"""`core.coaching_note` -- storage shape and append-on-repair rule only
(ticket 26; no generation logic lives here, that is phase 9's job)."""
from __future__ import annotations

import sqlite3

import pytest

from core.coaching_note import (
    all_coaching_notes_for,
    latest_coaching_note_for,
    store_coaching_note,
)


class TestStoreCoachingNote:
    def test_stores_and_reads_back(self, conn: sqlite3.Connection):
        store_coaching_note(conn, "2026-08", "Solid month overall.")
        note = latest_coaching_note_for(conn, "2026-08")
        assert note is not None
        assert note["body"] == "Solid month overall."
        assert note["period_key"] == "2026-08"

    def test_no_note_yet_returns_none(self, conn: sqlite3.Connection):
        assert latest_coaching_note_for(conn, "2026-08") is None

    def test_rejects_empty_period_key_or_body(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            store_coaching_note(conn, "  ", "text")
        with pytest.raises(ValueError):
            store_coaching_note(conn, "2026-08", "   ")


class TestAppendOnRepairNeverUpdates:
    def test_a_second_note_for_the_same_period_appends_rather_than_overwrites(
        self, conn: sqlite3.Connection
    ):
        store_coaching_note(conn, "2026-08", "First draft, before a Correction.")
        store_coaching_note(conn, "2026-08", "Revised, after the Correction re-folded the month.")

        all_notes = all_coaching_notes_for(conn, "2026-08")
        assert len(all_notes) == 2
        assert all_notes[0]["body"] == "First draft, before a Correction."
        assert all_notes[1]["body"] == "Revised, after the Correction re-folded the month."

        latest = latest_coaching_note_for(conn, "2026-08")
        assert latest["body"] == "Revised, after the Correction re-folded the month."

    def test_no_update_path_exists_on_this_module(self):
        import core.coaching_note as mod

        assert not hasattr(mod, "update_coaching_note")

    def test_different_periods_never_collide(self, conn: sqlite3.Connection):
        store_coaching_note(conn, "2026-08", "August note.")
        store_coaching_note(conn, "2026-09", "September note.")
        assert latest_coaching_note_for(conn, "2026-08")["body"] == "August note."
        assert latest_coaching_note_for(conn, "2026-09")["body"] == "September note."
