"""`core.coaching_regen_queue` -- the write side of the coaching-note
regeneration queue (ticket 26/30), and the end-to-end proof that a real
Correction/Backfill write path now actually queues a regeneration, which
was this ticket's whole flagged gap (see `notifier_ops.coaching`'s and
migration `0016`'s own docstrings)."""
from __future__ import annotations

import sqlite3
from datetime import date

from core.coaching_note import store_coaching_note
from core.coaching_regen_queue import (
    period_key_for,
    queue_regeneration_for_range,
    queue_regeneration_if_needed,
)
from core.habit_log import log_completion, void_completion
from core.habits import ScheduleKind, create_habit
from notifier_ops.coaching import pending_regenerations, process_due_regenerations
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _weekday_habit(conn: sqlite3.Connection, start: date, weekdays: frozenset[int]) -> int:
    return create_habit(conn, _area_id(conn), "Gym", ScheduleKind.WEEKDAY_SET, start, weekdays=weekdays)


class TestQueueRegenerationIfNeeded:
    def test_no_op_when_no_note_exists_yet_for_that_month(self, conn: sqlite3.Connection):
        queue_regeneration_if_needed(conn, date(2026, 8, 15))
        assert pending_regenerations(conn) == []

    def test_queues_when_a_note_already_exists(self, conn: sqlite3.Connection):
        store_coaching_note(conn, "2026-08", "August was fine.")
        queue_regeneration_if_needed(conn, date(2026, 8, 15))
        pending = pending_regenerations(conn)
        assert len(pending) == 1
        assert pending[0]["period_key"] == "2026-08"

    def test_a_second_call_for_the_same_month_does_not_double_queue(
        self, conn: sqlite3.Connection
    ):
        store_coaching_note(conn, "2026-08", "August was fine.")
        queue_regeneration_if_needed(conn, date(2026, 8, 3))
        queue_regeneration_if_needed(conn, date(2026, 8, 27))  # same month, different day
        assert len(pending_regenerations(conn)) == 1

    def test_a_new_pending_row_is_allowed_once_the_first_is_processed(
        self, conn: sqlite3.Connection
    ):
        """Dedup only refuses a second *unprocessed* row -- once the
        first is drained, a later repair to the same month may queue
        again."""
        store_coaching_note(conn, "2026-08", "August was fine.")
        queue_regeneration_if_needed(conn, date(2026, 8, 3))

        def _model(prompt: str) -> str:
            return "revised note"

        process_due_regenerations(conn, date(2026, 9, 2), _model)
        assert pending_regenerations(conn) == []

        queue_regeneration_if_needed(conn, date(2026, 8, 20))
        assert len(pending_regenerations(conn)) == 1


class TestQueueRegenerationForRange:
    def test_queues_every_closed_month_touched_by_the_range(self, conn: sqlite3.Connection):
        store_coaching_note(conn, "2026-06", "June")
        store_coaching_note(conn, "2026-07", "July")
        store_coaching_note(conn, "2026-08", "August")

        queue_regeneration_for_range(
            conn, date(2026, 6, 15), date(2026, 8, 10), today=date(2026, 9, 1)
        )
        period_keys = {row["period_key"] for row in pending_regenerations(conn)}
        assert period_keys == {"2026-06", "2026-07", "2026-08"}

    def test_never_queues_the_still_open_current_month(self, conn: sqlite3.Connection):
        store_coaching_note(conn, "2026-08", "August")
        store_coaching_note(conn, "2026-09", "September (should not exist yet, but even if it did)")

        queue_regeneration_for_range(
            conn, date(2026, 8, 1), date(2026, 9, 15), today=date(2026, 9, 10)
        )
        period_keys = {row["period_key"] for row in pending_regenerations(conn)}
        assert period_keys == {"2026-08"}

    def test_empty_or_inverted_range_is_a_no_op(self, conn: sqlite3.Connection):
        store_coaching_note(conn, "2026-08", "August")
        queue_regeneration_for_range(conn, date(2026, 8, 10), date(2026, 8, 10), today=date(2026, 9, 1))
        queue_regeneration_for_range(conn, date(2026, 8, 20), date(2026, 8, 10), today=date(2026, 9, 1))
        assert pending_regenerations(conn) == []


class TestPeriodKeyFormatMatchesNotifierOps:
    def test_matches_notifier_ops_coaching_format(self):
        from notifier_ops.coaching import period_key_for as notifier_period_key_for

        d = date(2026, 3, 17)
        assert period_key_for(d) == notifier_period_key_for(d) == "2026-03"


class TestRealCorrectionQueuesEndToEnd:
    """The actual gap: `queue_regeneration` (or now, its `core`-side
    equivalent) previously had no production caller anywhere. This
    exercises the real write path (`void_completion`) rather than the
    queue module directly."""

    def test_correcting_a_completion_inside_a_closed_month_queues_exactly_that_month(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 6, 1)
        habit_id = _weekday_habit(conn, start, frozenset({0, 1, 2, 3, 4, 5, 6}))  # every day
        completed_on = date(2026, 6, 10)
        log_completion(conn, habit_id, completed_on, date(2026, 7, 15), source=Source.SCRIPT)

        # The month already has a generated coaching note (as it would,
        # in production, once July 1st's scheduled generation had run).
        store_coaching_note(conn, "2026-06", "June: solid month.")

        void_completion(conn, habit_id, completed_on, date(2026, 7, 15))

        pending = pending_regenerations(conn)
        assert len(pending) == 1
        assert pending[0]["period_key"] == "2026-06"

    def test_repeating_the_identical_repair_does_not_double_queue(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 6, 1)
        habit_id = _weekday_habit(conn, start, frozenset({0, 1, 2, 3, 4, 5, 6}))
        completed_on = date(2026, 6, 10)
        log_completion(conn, habit_id, completed_on, date(2026, 7, 15), source=Source.SCRIPT)
        store_coaching_note(conn, "2026-06", "June: solid month.")

        void_completion(conn, habit_id, completed_on, date(2026, 7, 15))
        # Re-log then re-void the same day again -- a second, identical
        # repair to the same closed month.
        log_completion(conn, habit_id, completed_on, date(2026, 7, 16), source=Source.SCRIPT)
        void_completion(conn, habit_id, completed_on, date(2026, 7, 16))

        assert len(pending_regenerations(conn)) == 1

    def test_an_ordinary_same_month_completion_never_queues_anything(
        self, conn: sqlite3.Connection
    ):
        """No note has been generated yet for the still-open current
        month, so an ordinary (non-repair) Completion must not queue a
        regeneration -- proving the "does a note exist" gate, not a
        Backfill/Correction branch, is what filters ordinary writes."""
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)
        assert pending_regenerations(conn) == []

    def test_drain_actually_regenerates_and_appends_rather_than_overwrites(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 6, 1)
        habit_id = _weekday_habit(conn, start, frozenset({0, 1, 2, 3, 4, 5, 6}))
        completed_on = date(2026, 6, 10)
        log_completion(conn, habit_id, completed_on, date(2026, 7, 15), source=Source.SCRIPT)
        store_coaching_note(conn, "2026-06", "June: solid month.")

        void_completion(conn, habit_id, completed_on, date(2026, 7, 15))
        assert len(pending_regenerations(conn)) == 1

        def _model(prompt: str) -> str:
            return "June, revised after a correction."

        bodies = process_due_regenerations(conn, date(2026, 7, 16), _model)
        assert bodies == ["June, revised after a correction."]

        from core.coaching_note import all_coaching_notes_for

        notes = all_coaching_notes_for(conn, "2026-06")
        assert len(notes) == 2  # appended, never overwritten (LVTM-0026)
        assert notes[-1]["body"] == "June, revised after a correction."
