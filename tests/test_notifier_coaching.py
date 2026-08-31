"""The monthly coaching note: schedule, storage, append-on-repair, and
the regeneration queue."""
from __future__ import annotations

import sqlite3
from datetime import date

from core.coaching_note import all_coaching_notes_for, latest_coaching_note_for
from notifier_ops.coaching import (
    generate_coaching_note,
    pending_regenerations,
    previous_month_start,
    process_due_regenerations,
    queue_regeneration,
    should_generate_coaching_note,
)
from notifier_ops.sent import NO_ENTITY, was_sent


def _counting_model(calls: list[str]):
    def _model(prompt: str) -> str:
        calls.append(prompt)
        return "A short coaching note for the month."

    return _model


class TestSchedule:
    def test_only_true_on_the_1st(self, conn: sqlite3.Connection):
        assert should_generate_coaching_note(conn, date(2026, 8, 2)) is False
        assert should_generate_coaching_note(conn, date(2026, 9, 1)) is True

    def test_false_once_already_generated_for_that_month(self, conn: sqlite3.Connection):
        calls: list[str] = []
        generate_coaching_note(conn, previous_month_start(date(2026, 9, 1)), _counting_model(calls), date(2026, 9, 1))
        assert should_generate_coaching_note(conn, date(2026, 9, 1)) is False

    def test_january_rolls_back_to_december(self):
        assert previous_month_start(date(2026, 1, 1)) == date(2025, 12, 1)


class TestGeneration:
    def test_generates_and_stores_exactly_one_call(self, conn: sqlite3.Connection):
        calls: list[str] = []
        body = generate_coaching_note(conn, date(2026, 8, 1), _counting_model(calls), date(2026, 9, 1))
        assert len(calls) == 1
        assert latest_coaching_note_for(conn, "2026-08")["body"] == body
        assert was_sent(conn, "coaching_note", NO_ENTITY, "2026-08-01")


class TestRepairAppendsRatherThanOverwrites:
    def test_a_second_generation_for_the_same_month_appends(self, conn: sqlite3.Connection):
        calls: list[str] = []
        generate_coaching_note(conn, date(2026, 8, 1), _counting_model(calls), date(2026, 9, 1))

        # A repair queues a regeneration rather than editing in place.
        queue_regeneration(conn, "2026-08", "2026-09-02T00:00:00Z")
        process_due_regenerations(conn, date(2026, 9, 2), _counting_model(calls))

        all_notes = all_coaching_notes_for(conn, "2026-08")
        assert len(all_notes) == 2
        latest = latest_coaching_note_for(conn, "2026-08")
        assert latest["id"] == all_notes[-1]["id"]
        # The superseded note is still readable via a direct row fetch.
        assert all_notes[0]["body"] is not None

    def test_processing_marks_the_queue_row_done_and_it_is_never_processed_twice(
        self, conn: sqlite3.Connection
    ):
        calls: list[str] = []
        generate_coaching_note(conn, date(2026, 8, 1), _counting_model(calls), date(2026, 9, 1))
        queue_regeneration(conn, "2026-08", "2026-09-02T00:00:00Z")

        assert len(pending_regenerations(conn)) == 1
        process_due_regenerations(conn, date(2026, 9, 2), _counting_model(calls))
        assert pending_regenerations(conn) == []

        # A second drain call finds nothing pending -- idempotent.
        bodies = process_due_regenerations(conn, date(2026, 9, 3), _counting_model(calls))
        assert bodies == []
