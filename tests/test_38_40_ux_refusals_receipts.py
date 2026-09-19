"""Regression tests for tickets 38 & 40: UX refusals and backfill receipts.

Ticket 38:
- D1: Refusals must name entities, not leak row ids
- D2: "Candidates: any Allowance" is placeholder text; compute actual candidates
- D3: Ambiguous Habit questions should name the candidates

Ticket 40:
- D4: A receipt names the date when the day is not today

Implementation spec at updates/in-progress/38-ux-refusals-leak-row-ids-and-name-no-candidates.md
and updates/in-progress/40-ux-a-backfill-receipt-never-names-the-day-it-wrote.md
"""
from __future__ import annotations

import re

import pytest
import sqlite3
from datetime import date, timedelta

from bot_ops.execute import execute_operations
from bot_ops.humanize_refusal import humanize_refusal
from bot_ops.operations import CompletionOperation, EntryOperation
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.habits import ScheduleKind, create_habit
from core.units import Unit
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _habit(conn: sqlite3.Connection, name: str = "Gym", start: date = date(2026, 8, 3)) -> int:
    return create_habit(
        conn, _area_id(conn), name, ScheduleKind.WEEKDAY_SET, start,
        weekdays=frozenset(range(7)),
    )


def _allowance(
    conn: sqlite3.Connection, name: str, unit: Unit = Unit.USD, bound: int = 5000,
    start: date = date(2026, 8, 1),
) -> int:
    return create_allowance(
        conn, _area_id(conn, "Financial"), name, Direction.CAP, AllowancePeriod.MONTH,
        unit, bound, start,
    )


class TestHumanizeRefusal:
    """D1: Translate entity IDs to names at the message boundary."""

    def test_1_ids_are_translated(self, conn: sqlite3.Connection):
        """Test that entity ids (habit 7, allowance 5, etc) are replaced
        with their names. Log a completion twice to trigger the duplicate
        error from core."""
        habit_id = _habit(conn, "Gym")
        start = date(2026, 8, 3)

        # First completion succeeds
        op1 = CompletionOperation(habit_id=habit_id, habit_name="Gym", completed_on=str(start))
        result1 = execute_operations(conn, [op1], start)
        assert len(result1.receipts) == 1

        # Second completion on same day raises (but gets humanized)
        op2 = CompletionOperation(habit_id=habit_id, habit_name="Gym", completed_on=str(start))
        result2 = execute_operations(conn, [op2], start)

        # Should have a Question with humanized name, not "habit X"
        assert len(result2.questions) == 1
        question_text = result2.questions[0].text
        # Should contain the habit name, not "habit X"
        assert "Gym" in question_text
        # Make sure we don't have "habit <digits>"
        assert not re.search(r"\bhabit\s+\d+\b", question_text)

    def test_2_unknown_id_left_alone(self, conn: sqlite3.Connection):
        """An id that doesn't exist in the database is left unchanged,
        not substituted with a placeholder."""
        text = "Entry unit USD does not match allowance 99999's unit COUNT"
        result = humanize_refusal(conn, text)
        # The id doesn't exist, so text should be unchanged
        assert result == text

    def test_3_soft_deleted_entity_still_resolves(self, conn: sqlite3.Connection):
        """A soft-deleted entity can still be resolved by humanize_refusal
        because it looks in the BASE table, not the _live view."""
        habit_id = _habit(conn, "Old Habit")

        # Soft-delete the habit
        conn.execute("UPDATE habit SET deleted_at = ? WHERE id = ?", ("2026-08-10T12:00:00Z", habit_id))
        conn.commit()

        # Humanize a message about this deleted habit
        text = f"habit {habit_id} is soft-deleted"
        result = humanize_refusal(conn, text)

        # Should contain the name even though it's deleted
        assert "Old Habit" in result
        # Should not contain "habit X"
        assert not re.search(r"\bhabit\s+\d+\b", result)


class TestEntryQuestion:
    """D2: "Candidates: any Allowance" is placeholder text."""

    def test_4_no_allowance_in_unit(self, conn: sqlite3.Connection):
        """When no Allowance uses the Entry's unit, say so plainly and
        don't print 'any Allowance'."""
        # Create an allowance with USD, but try to log MINUTES
        _allowance(conn, "Test", Unit.USD)

        op = EntryOperation(
            amount=45,
            unit="MINUTES",
            occurred_on="2026-08-20",
            allowance_ids=(),
            candidate_names=(),
        )
        result = execute_operations(conn, [op], date(2026, 8, 20))

        assert len(result.questions) == 1
        question_text = result.questions[0].text
        # Should say there's no Allowance in MINUTES
        assert "no Allowance measured in MINUTES" in question_text
        # Should NOT contain the placeholder "any Allowance"
        assert "any Allowance" not in question_text

    def test_5_candidates_named_and_unstarted_excluded(self, conn: sqlite3.Connection):
        """When Allowances exist with this unit, name them. Exclude any that
        haven't started yet."""
        # Create two USD allowances: one started, one future
        _allowance(conn, "Dining", Unit.USD, start=date(2026, 8, 1))
        _allowance(conn, "Future", Unit.USD, start=date(2026, 9, 1))

        op = EntryOperation(
            amount=1200,
            unit="USD",
            occurred_on="2026-08-20",
            allowance_ids=(),
            candidate_names=(),
        )
        result = execute_operations(conn, [op], date(2026, 8, 20))

        assert len(result.questions) == 1
        question_text = result.questions[0].text
        # Should name the started allowance
        assert "Dining" in question_text
        # Should NOT name the future allowance (hasn't started)
        assert "Future" not in question_text
        # Should NOT contain placeholder
        assert "any Allowance" not in question_text


class TestCompletionQuestion:
    """D3: Ambiguous Habit questions should name candidates."""

    def test_6_habit_question_names_candidates(self, conn: sqlite3.Connection):
        """When multiple Habits match loosely, name them."""
        # Create two similar habit names
        _habit(conn, "Morning walk")
        _habit(conn, "Evening walk")

        op = CompletionOperation(habit_id=None, habit_name="walk", completed_on="2026-08-10")
        result = execute_operations(conn, [op], date(2026, 8, 10))

        assert len(result.questions) == 1
        question_text = result.questions[0].text
        # Should name both candidates
        assert "Morning walk" in question_text
        assert "Evening walk" in question_text
        # Should name the query term
        assert "walk" in question_text


class TestBackfillReceipts:
    """D4: A receipt names the date when the day is not today."""

    def test_7_backfilled_completion_names_date_same_day_does_not(self, conn: sqlite3.Connection):
        """A completion backfilled to a past day names the date.
        A same-day completion does not."""
        habit_id = _habit(conn, "Gym")
        today = date(2026, 8, 10)

        # First: same-day completion (should NOT have date)
        op_today = CompletionOperation(habit_id=habit_id, habit_name="Gym", completed_on=str(today))
        result_today = execute_operations(conn, [op_today], today)

        assert len(result_today.receipts) == 1
        receipt_text_today = result_today.receipts[0].text
        # Same-day should NOT include a date
        assert "backfilled" not in receipt_text_today.lower()
        # Should just be "✅ Gym done — streak 1"
        assert "✅ Gym done" in receipt_text_today
        assert "streak" in receipt_text_today

        # Second: backfilled completion (should have date)
        backfill_date = today - timedelta(days=3)  # 3 days ago
        op_backfill = CompletionOperation(
            habit_id=habit_id, habit_name="Gym", completed_on=str(backfill_date)
        )
        result_backfill = execute_operations(conn, [op_backfill], today)

        assert len(result_backfill.receipts) == 1
        receipt_text_backfill = result_backfill.receipts[0].text
        # Backfilled should include date and (backfilled) label
        assert "backfilled" in receipt_text_backfill.lower()
        # Should have the date in format like "Mon 07 Aug"
        assert re.search(r"[A-Z][a-z]{2}\s+\d+\s+[A-Z][a-z]{2}", receipt_text_backfill)

    def test_8_backfilled_entry_names_date(self, conn: sqlite3.Connection):
        """A backfilled Entry names the date it was logged to."""
        allowance_id = _allowance(conn, "Dining", Unit.USD)
        today = date(2026, 8, 10)
        backfill_date = today - timedelta(days=2)  # 2 days ago

        op = EntryOperation(
            amount=1200,
            unit="USD",
            occurred_on=str(backfill_date),
            allowance_ids=(allowance_id,),
        )
        result = execute_operations(conn, [op], today)

        assert len(result.receipts) == 1
        receipt_text = result.receipts[0].text
        # Should include (backfilled) and the date
        assert "backfilled" in receipt_text.lower()
        # Should have date format
        assert re.search(r"[A-Z][a-z]{2}\s+\d+\s+[A-Z][a-z]{2}", receipt_text)


class TestExistingBehaviorPreserved:
    """Ensure we didn't break existing functionality."""

    def test_same_day_entry_has_no_date(self, conn: sqlite3.Connection):
        """Same-day Entries should not include the date."""
        allowance_id = _allowance(conn, "Dining", Unit.USD)
        today = date(2026, 8, 10)

        op = EntryOperation(
            amount=1200,
            unit="USD",
            occurred_on=str(today),
            allowance_ids=(allowance_id,),
        )
        result = execute_operations(conn, [op], today)

        assert len(result.receipts) == 1
        receipt_text = result.receipts[0].text
        # Should NOT include date or backfilled
        assert "backfilled" not in receipt_text.lower()
        # Should be terse: just "✅ Entry #X ..."
        assert "✅" in receipt_text


class TestFoundInReview:
    """Three defects adversarial review found in the first pass."""

    def test_a_future_dated_entry_is_refused_not_labelled_backfilled(
        self, conn: sqlite3.Connection
    ):
        """⚠️ `log_completion` and `add_reading` have always refused a
        future date; `create_entry` did not, and nothing upstream did
        either -- the classifier only checks the string parses as a date.

        Printing the date on the receipt (40) is what exposed it: a
        future Entry came back labelled "(backfilled)", the opposite of
        what happened. The label was only the symptom. `Remaining`,
        Breach and the XP fold all read the Entry log by `occurred_on`,
        so a mis-resolved "next Tuesday" spends a week nobody has lived
        and can book a Breach for it."""
        from core.entries import create_entry
        from core.units import Unit

        today = date(2026, 9, 6)
        allowance_id = _allowance(conn, "Dining", start=date(2026, 9, 1))
        with pytest.raises(ValueError, match="future date"):
            create_entry(
                conn, 1200, Unit.USD, today + timedelta(days=10),
                [allowance_id], today=today, source=Source.SCRIPT,
            )
        assert conn.execute("SELECT COUNT(*) c FROM entry").fetchone()["c"] == 0

    def test_humanize_refusal_survives_a_lookup_that_raises(
        self, conn: sqlite3.Connection
    ):
        """Cosmetics must never cost the user their message. This runs on
        the way to *delivering* a refusal, so a raise here is swallowed by
        `bot.py`'s poller and the person gets silence -- strictly worse
        than the leaked id it exists to hide. An id too large for SQLite
        raises OverflowError, which is not a `sqlite3.Error`."""
        huge = "9" * 400
        text = f"habit {huge} is soft-deleted"
        assert humanize_refusal(conn, text) == text

    def test_a_short_name_matching_everything_asks_for_more_not_a_wall(
        self, conn: sqlite3.Connection
    ):
        """Loose containment means "a" matches almost every Habit. Naming
        twenty of them is less usable than naming none."""
        for i in range(8):
            create_habit(
                conn, _area_id(conn), f"Habit alpha {i}", ScheduleKind.WEEKDAY_SET,
                date(2026, 9, 1), weekdays=frozenset(range(7)),
            )
        result = execute_operations(
            conn,
            [CompletionOperation(habit_id=None, habit_name="a", completed_on="2026-09-06")],
            date(2026, 9, 6),
        )
        text = result.questions[0].text
        assert "matches 8 habits" in text
        assert "Habit alpha 0" not in text

    def test_the_done_button_shares_the_completion_receipt_builder(self):
        """`bot_ops.execute_actions` built its own copy of the completion
        receipt, so ticket 40's date suffix was missing there. That path
        pins both dates to today and so cannot backfill *today* -- but a
        second copy of the wording is how it would silently regress."""
        import inspect

        from bot_ops import execute_actions

        source = inspect.getsource(execute_actions)
        assert "completion_receipt_text" in source
        assert "done — streak" not in source
