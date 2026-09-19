"""Windows are delivery ranges, not instants: a run inside a window
sends; past it, silent, with no catch-up."""
from __future__ import annotations

import sqlite3
from datetime import datetime

from notifier_ops.reminder import build_reminders
from notifier_ops.schedule import due_check_in, due_last_call, due_reminders
from notifier_ops.sent import NO_ENTITY, record_sent
from core.sources import Source


class TestCheckInWindow:
    def test_before_the_window_is_not_due(self, conn: sqlite3.Connection):
        assert due_check_in(conn, datetime(2026, 8, 30, 7, 59)) is False

    def test_at_the_window_start_is_due(self, conn: sqlite3.Connection):
        assert due_check_in(conn, datetime(2026, 8, 30, 8, 0)) is True

    def test_a_late_run_inside_the_window_is_still_due(self, conn: sqlite3.Connection):
        assert due_check_in(conn, datetime(2026, 8, 30, 8, 47)) is True

    def test_after_the_window_closes_is_silent(self, conn: sqlite3.Connection):
        assert due_check_in(conn, datetime(2026, 8, 30, 14, 0)) is False

    def test_already_sent_today_is_not_due_again(self, conn: sqlite3.Connection):
        record_sent(conn, "checkin", NO_ENTITY, "2026-08-30", "2026-08-30T08:05:00Z")
        assert due_check_in(conn, datetime(2026, 8, 30, 9, 0)) is False

    def test_a_missed_day_costs_nothing_the_next_day(self, conn: sqlite3.Connection):
        assert due_check_in(conn, datetime(2026, 8, 30, 14, 0)) is False  # missed entirely
        assert due_check_in(conn, datetime(2026, 8, 31, 8, 30)) is True  # fresh tomorrow


class TestLastCallWindow:
    def test_inside_the_window_is_due(self, conn: sqlite3.Connection):
        assert due_last_call(conn, datetime(2026, 8, 30, 21, 30)) is True

    def test_outside_the_window_is_silent(self, conn: sqlite3.Connection):
        assert due_last_call(conn, datetime(2026, 8, 30, 23, 1)) is False


class TestReminderHasNoWindow:
    def test_due_reminders_returns_item_ids_regardless_of_time_of_day(self, conn: sqlite3.Connection):
        from datetime import date

        from core.items import Kind, create_item

        area_id = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
        item_id = create_item(conn, Kind.TASK, "Call the dentist", area_id, due_date=date(2026, 8, 5), source=Source.SCRIPT)
        conn.execute("UPDATE item SET due_time = '14:00' WHERE id = ?", (item_id,))
        conn.commit()

        assert due_reminders(conn, datetime(2026, 8, 5, 13, 30)) == [item_id]
        assert due_reminders(conn, datetime(2026, 8, 5, 3, 0)) == []  # not due yet, no window rejection either


class TestIdempotence:
    def test_running_build_reminders_twice_sends_once(self, conn: sqlite3.Connection):
        from datetime import date

        from core.items import Kind, create_item

        area_id = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
        item_id = create_item(conn, Kind.TASK, "Call the dentist", area_id, due_date=date(2026, 8, 5), source=Source.SCRIPT)
        conn.execute("UPDATE item SET due_time = '14:00' WHERE id = ?", (item_id,))
        conn.commit()

        first = build_reminders(conn, datetime(2026, 8, 5, 13, 30))
        second = build_reminders(conn, datetime(2026, 8, 5, 13, 31))
        assert len(first) == 1
        assert second == []
