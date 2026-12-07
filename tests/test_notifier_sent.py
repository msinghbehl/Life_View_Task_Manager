"""`notifications_sent` -- the one table the nightly job writes."""
from __future__ import annotations

import sqlite3

import pytest

from notifier_ops.sent import NO_ENTITY, record_sent, was_sent


class TestWasSentRecordSent:
    def test_unseen_key_is_not_sent(self, conn: sqlite3.Connection):
        assert was_sent(conn, "checkin", NO_ENTITY, "2026-08-30") is False

    def test_recording_marks_it_sent(self, conn: sqlite3.Connection):
        record_sent(conn, "checkin", NO_ENTITY, "2026-08-30", "2026-08-30T08:00:00Z")
        assert was_sent(conn, "checkin", NO_ENTITY, "2026-08-30") is True

    def test_different_period_start_is_a_different_key(self, conn: sqlite3.Connection):
        record_sent(conn, "checkin", NO_ENTITY, "2026-08-30", "2026-08-30T08:00:00Z")
        assert was_sent(conn, "checkin", NO_ENTITY, "2026-08-31") is False

    def test_different_kind_is_a_different_key(self, conn: sqlite3.Connection):
        record_sent(conn, "checkin", NO_ENTITY, "2026-08-30", "2026-08-30T08:00:00Z")
        assert was_sent(conn, "last_call", NO_ENTITY, "2026-08-30") is False

    def test_different_entity_id_is_a_different_key(self, conn: sqlite3.Connection):
        record_sent(conn, "backfill_habit", 1, "2026-08-29", "2026-08-30T08:00:00Z")
        assert was_sent(conn, "backfill_habit", 2, "2026-08-29") is False

    def test_two_entity_less_kinds_never_collide_via_the_sentinel(self, conn: sqlite3.Connection):
        """Regression: with a real NULL, SQLite's UNIQUE would silently
        admit two `checkin` rows for the same date. The sentinel closes
        that -- a second attempt at the same key must raise, not insert."""
        record_sent(conn, "checkin", NO_ENTITY, "2026-08-30", "2026-08-30T08:00:00Z")
        with pytest.raises(sqlite3.IntegrityError):
            record_sent(conn, "checkin", NO_ENTITY, "2026-08-30", "2026-08-30T09:00:00Z")

    def test_recording_is_the_only_write_this_module_can_make(self):
        import notifier_ops.sent as mod

        public_names = [n for n in dir(mod) if not n.startswith("_")]
        write_fns = [n for n in public_names if callable(getattr(mod, n)) and n != "was_sent"]
        assert write_fns == ["record_sent"]
