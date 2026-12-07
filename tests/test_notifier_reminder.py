"""`build_reminders` -- fires at T-30 for a dated+timed Task; a
timeless dated Task gets nothing; dedupe; Done/Snooze."""
from __future__ import annotations

import sqlite3
from datetime import date, datetime

from core.items import Kind, Status, create_item, get_item
from notifier_ops.reminder import build_reminders, handle_done, handle_snooze
from notifier_ops.sent import was_sent
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _timed_task(conn: sqlite3.Connection, body: str, due: date, time_str: str, lead: int | None = None) -> int:
    item_id = create_item(conn, Kind.TASK, body, _area_id(conn), due_date=due, source=Source.SCRIPT)
    conn.execute("UPDATE item SET due_time = ?, reminder_lead_minutes = ? WHERE id = ?", (time_str, lead, item_id))
    conn.commit()
    return item_id


class TestFiring:
    def test_fires_at_t_minus_30_for_a_dated_and_timed_task(self, conn: sqlite3.Connection):
        _timed_task(conn, "Call the dentist", date(2026, 8, 5), "14:00")
        pushes = build_reminders(conn, datetime(2026, 8, 5, 13, 30))
        assert len(pushes) == 1
        assert "Call the dentist" in pushes[0].text

    def test_does_not_fire_before_the_lead_window(self, conn: sqlite3.Connection):
        _timed_task(conn, "Call the dentist", date(2026, 8, 5), "14:00")
        pushes = build_reminders(conn, datetime(2026, 8, 5, 13, 0))
        assert pushes == []

    def test_a_dated_but_timeless_task_produces_no_reminder(self, conn: sqlite3.Connection):
        create_item(conn, Kind.TASK, "Water the plants", _area_id(conn), due_date=date(2026, 8, 5), source=Source.SCRIPT)
        pushes = build_reminders(conn, datetime(2026, 8, 5, 23, 59))
        assert pushes == []

    def test_a_custom_lead_override_is_honoured(self, conn: sqlite3.Connection):
        _timed_task(conn, "Standup", date(2026, 8, 5), "09:00", lead=5)
        # at T-10 it should not yet fire (lead is 5, not the 30 default)
        pushes = build_reminders(conn, datetime(2026, 8, 5, 8, 50))
        assert pushes == []
        pushes = build_reminders(conn, datetime(2026, 8, 5, 8, 55))
        assert len(pushes) == 1


class TestDedupe:
    def test_exactly_one_reminder_per_task(self, conn: sqlite3.Connection):
        item_id = _timed_task(conn, "Call the dentist", date(2026, 8, 5), "14:00")
        first = build_reminders(conn, datetime(2026, 8, 5, 13, 30))
        assert len(first) == 1
        assert was_sent(conn, "reminder", item_id, "2026-08-05T14:00:00")

        second = build_reminders(conn, datetime(2026, 8, 5, 13, 45))
        assert second == []

    def test_a_late_run_still_sends_once(self, conn: sqlite3.Connection):
        """No upper cutoff on lateness -- a run that first notices a
        past-due reminder still sends it, once."""
        _timed_task(conn, "Call the dentist", date(2026, 8, 5), "14:00")
        pushes = build_reminders(conn, datetime(2026, 8, 6, 9, 0))
        assert len(pushes) == 1


class TestDoneAndSnooze:
    def test_done_completes_the_task(self, conn: sqlite3.Connection):
        item_id = _timed_task(conn, "Call the dentist", date(2026, 8, 5), "14:00")
        handle_done(conn, item_id, date(2026, 8, 5))
        row = get_item(conn, item_id)
        assert row is not None
        assert row["status"] == Status.DONE.value

    def test_snooze_moves_the_due_time_forward_with_no_new_table(self, conn: sqlite3.Connection):
        item_id = _timed_task(conn, "Call the dentist", date(2026, 8, 5), "14:00")
        build_reminders(conn, datetime(2026, 8, 5, 13, 30))  # the original fires and is recorded

        handle_snooze(conn, item_id, datetime(2026, 8, 5, 13, 31))

        row = get_item(conn, item_id)
        assert row is not None
        assert (row["due_date"], row["due_time"]) != ("2026-08-05", "14:00")

        # The snoozed reminder is a fresh dedupe key -- it fires again.
        new_due = datetime.fromisoformat(f"{row['due_date']}T{row['due_time']}:00")
        pushes = build_reminders(conn, new_due)
        assert len(pushes) == 1
