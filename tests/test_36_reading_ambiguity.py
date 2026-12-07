"""Test 36: Reading writes require unambiguous Goal identification.

Tests for the guard that prevents a Reading from silently targeting the wrong
Goal when multiple Goals share the same unit. Per spec:
- D1: A Reading may be written unattended iff exactly one live measured Goal
  uses that unit
- D2: When two or more Goals share a unit, corroborate with goal_name
- The guard lives in _execute_reading and returns Question when ambiguous

Each test is shaped: setup goals/allowances -> construct operation -> verify
the outcome (Receipt vs Question) and the database state.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from bot_ops.execute import execute_operations
from bot_ops.operations import ReadingOperation
from bot_ops.receipts import Question, Receipt
from core.goals import GoalKind, MeasureKind, create_goal
from core.units import Unit


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _measured_goal(
    conn: sqlite3.Connection,
    name: str,
    start: int,
    target: int,
    measure_kind: MeasureKind,
    unit: Unit = Unit.POUNDS,
) -> int:
    return create_goal(
        conn,
        _area_id(conn),
        name,
        GoalKind.DATED,
        target_date=date(2027, 1, 1),
        unit=unit,
        measure_kind=measure_kind,
        start_value=start,
        target_value=target,
    )


class TestReadingAmbiguity:
    """Test 1: The reported bug — two USD Goals, no unambiguous match."""

    def test_two_usd_goals_unmatched_goal_name_returns_question_not_receipt(
        self, conn: sqlite3.Connection
    ):
        """When two or more measured Goals share a unit, a Reading
        targeting one needs the goal_name to corroborate it. Without
        corroboration, _execute_reading returns a Question instead of
        writing a Receipt.

        This is the exact scenario from the bug report: "put $500 into
        savings" was classified as a Reading against a debt-payoff Goal
        (the nearest one sharing USD), even though "savings" doesn't match
        the Goal's name. Assert that it now returns a Question instead."""

        # Setup: two USD-measured Goals
        _measured_goal(
            conn,
            name="Monthly saving Fund",
            start=0,
            target=50000,
            measure_kind=MeasureKind.SUM,
            unit=Unit.USD,
        )
        debt_goal_id = _measured_goal(
            conn,
            name="Clear the credit card",
            start=50000,
            target=0,
            measure_kind=MeasureKind.LEVEL,
            unit=Unit.USD,
        )

        # Before: zero goal_reading rows
        before_count = conn.execute("SELECT COUNT(*) AS n FROM goal_reading").fetchone()["n"]
        assert before_count == 0

        # Execute a Reading with goal_name that matches neither Goal name
        op = ReadingOperation(
            goal_id=debt_goal_id,
            amount=50000,  # $500.00
            occurred_on="2026-09-18",
            goal_name="Investment",  # Matches neither "Monthly saving Fund" nor "Clear the credit card"
        )
        result = execute_operations(conn, [op], date(2026, 9, 18))

        # Assert: a Question was returned, not a Receipt
        assert len(result.receipts) == 0, "Expected no Receipt; _execute_reading should ask instead"
        assert len(result.questions) == 1, "Expected one Question"
        assert isinstance(result.questions[0], Question)

        # Assert: no goal_reading row was written (the bug is a write)
        after_count = conn.execute("SELECT COUNT(*) AS n FROM goal_reading").fetchone()["n"]
        assert after_count == before_count, "goal_reading row count must not change when asking"

    def test_unambiguous_unit_writes_unattended_even_if_goal_name_unrelated(
        self, conn: sqlite3.Connection
    ):
        """When exactly one measured Goal uses a unit, the Reading is
        written unattended, even if goal_name is unrelated or missing.
        This test stops the fix from over-blocking: the guard must check
        unit ambiguity first.

        A POUNDS-only Goal should accept a Reading even if goal_name is
        unrelated or absent, because there is no ambiguity."""

        # Setup: exactly one POUNDS Goal
        weight_goal_id = _measured_goal(
            conn,
            name="Lose weight",
            start=2000,  # 200.0 lbs
            target=1800,  # 180.0 lbs
            measure_kind=MeasureKind.LEVEL,
            unit=Unit.POUNDS,
        )

        # Execute a Reading with an unrelated goal_name
        op = ReadingOperation(
            goal_id=weight_goal_id,
            amount=1950,  # 195.0 lbs
            occurred_on="2026-09-18",
            goal_name="height",  # Unrelated to the actual Goal name
        )
        result = execute_operations(conn, [op], date(2026, 9, 18))

        # Assert: a Receipt was returned (written unattended)
        assert len(result.receipts) == 1, "Expected Receipt; unambiguous unit should write"
        assert len(result.questions) == 0, "Expected no Question"
        assert isinstance(result.receipts[0], Receipt)

        # Assert: exactly one goal_reading row was written
        count = conn.execute("SELECT COUNT(*) AS n FROM goal_reading").fetchone()["n"]
        assert count == 1

    def test_two_usd_goals_matching_goal_name_writes_to_correct_goal(
        self, conn: sqlite3.Connection
    ):
        """When goal_name corroborates the Goal the classifier picked,
        the Reading lands on that Goal even though the unit is shared.
        Loose matching: case-insensitive substring either way."""

        # Setup: two USD Goals
        savings_goal_id = _measured_goal(
            conn,
            name="Monthly saving Fund",
            start=0,
            target=50000,
            measure_kind=MeasureKind.SUM,
            unit=Unit.USD,
        )
        _measured_goal(
            conn,
            name="Clear the credit card",
            start=50000,
            target=0,
            measure_kind=MeasureKind.LEVEL,
            unit=Unit.USD,
        )

        op = ReadingOperation(
            goal_id=savings_goal_id,
            amount=10000,  # $100.00
            occurred_on="2026-09-18",
            goal_name="Monthly saving",  # corroborates "Monthly saving Fund"
        )
        result = execute_operations(conn, [op], date(2026, 9, 18))

        assert len(result.receipts) == 1
        assert isinstance(result.receipts[0], Receipt)

        reading = conn.execute(
            "SELECT goal_id, amount FROM goal_reading WHERE goal_id = ?",
            (savings_goal_id,),
        ).fetchone()
        assert reading is not None, "a corroborated Reading should be written"
        assert reading["amount"] == 10000

    def test_goal_name_naming_a_different_goal_asks_rather_than_redirecting(
        self, conn: sqlite3.Connection
    ):
        """⚠️ Two disagreeing signals are uncertainty, not permission.

        When the classifier picks Goal A but the message called it
        something matching Goal B, an earlier implementation silently
        wrote to B -- resolving the conflict by letting a loose substring
        override the model. That is the reported bug with a different
        cause: a Reading landing on a Goal nobody unambiguously named.
        It must ask, and write nothing."""
        savings_goal_id = _measured_goal(
            conn, name="Monthly saving Fund", start=0, target=50000,
            measure_kind=MeasureKind.SUM, unit=Unit.USD,
        )
        debt_goal_id = _measured_goal(
            conn, name="Clear the credit card", start=50000, target=0,
            measure_kind=MeasureKind.LEVEL, unit=Unit.USD,
        )

        before = conn.execute("SELECT COUNT(*) c FROM goal_reading").fetchone()["c"]
        op = ReadingOperation(
            goal_id=debt_goal_id,      # the classifier picked the debt Goal
            amount=50000,
            occurred_on="2026-09-18",
            goal_name="Monthly saving",        # but the message named the other one
        )
        result = execute_operations(conn, [op], date(2026, 9, 18))

        assert len(result.questions) == 1, "disagreement must ask"
        assert result.receipts == []
        after = conn.execute("SELECT COUNT(*) c FROM goal_reading").fetchone()["c"]
        assert after == before, "nothing may be written on either Goal"
        assert conn.execute(
            "SELECT COUNT(*) c FROM goal_reading WHERE goal_id = ?", (savings_goal_id,)
        ).fetchone()["c"] == 0

    def test_entry_and_ambiguous_reading_both_written_not_just_entry(
        self, conn: sqlite3.Connection
    ):
        """Test 4: One message producing an Entry AND an ambiguous Reading.
        The Entry should be written (and its Receipt returned), and the
        Reading should ask (return a Question). Both outcomes land in the
        same ExecutionResult, and nothing is lost.

        This proves that the guard lives in _execute_reading (not the
        parser), so a parsing failure doesn't discard the Entry."""

        from core.allowances import AllowancePeriod, Direction, create_allowance

        # Setup
        allowance_id = create_allowance(
            conn,
            _area_id(conn),
            "Monthly saving",
            Direction.FLOOR,
            AllowancePeriod.MONTH,
            Unit.USD,
            50000,  # $500.00
            date(2026, 9, 1),
        )
        _measured_goal(
            conn,
            name="Monthly saving Fund",
            start=0,
            target=100000,
            measure_kind=MeasureKind.SUM,
            unit=Unit.USD,
        )
        debt_goal_id = _measured_goal(
            conn,
            name="Clear the credit card",
            start=100000,
            target=0,
            measure_kind=MeasureKind.LEVEL,
            unit=Unit.USD,
        )

        # Operations: one Entry (unambiguous) + one Reading (ambiguous)
        ops = [
            # The Entry is unambiguous: it names a specific Allowance
            __import__("bot_ops.operations", fromlist=["EntryOperation"]).EntryOperation(
                amount=50000,  # $500.00
                unit="USD",
                occurred_on="2026-09-18",
                allowance_ids=(allowance_id,),
                candidate_names=(),
            ),
            # The Reading is ambiguous: goal_id points to debt, but goal_name is "Investment"
            ReadingOperation(
                goal_id=debt_goal_id,
                amount=50000,  # $500.00
                occurred_on="2026-09-18",
                goal_name="Investment",  # Matches neither "Monthly saving Fund" nor "Clear the credit card"
            ),
        ]

        result = execute_operations(conn, ops, date(2026, 9, 18))

        # Assert: Entry written (Receipt), Reading asks (Question)
        assert len(result.receipts) == 1, "Entry should produce a Receipt"
        assert len(result.questions) == 1, "Ambiguous Reading should produce a Question"

        # Assert: Entry row was written
        entry_count = conn.execute("SELECT COUNT(*) AS n FROM entry").fetchone()["n"]
        assert entry_count == 1

        # Assert: No goal_reading row was written (the Reading was not executed)
        reading_count = conn.execute("SELECT COUNT(*) AS n FROM goal_reading").fetchone()["n"]
        assert reading_count == 0

    def test_prompt_no_longer_teaches_manufacture_of_nonexistent_goals(self):
        """Test 5: The prompt string no longer contains the
        '$500 into savings' example that taught the model to emit Readings
        against Goals that might not exist. A string assertion on a prompt
        is legitimate here: the prompt *is* the defect."""
        from bot_ops import classifier_prompt
        import inspect

        # Read the classifier_prompt module's source code and verify it doesn't
        # contain the old bad example that taught the model to emit Readings
        # against Goals that might not exist.
        source = inspect.getsource(classifier_prompt)

        # Assert: the old bad example is gone
        assert '"$500 into savings"' not in source, (
            "Prompt source should not teach model to emit Readings against "
            "potentially non-existent Goals"
        )
        # Also check the specific phrase structure of the bad instruction
        assert "entry against a\n  spending Allowance AND a reading against a savings Goal" not in source, (
            "Prompt should not contain the exact bad instruction from the old prompt"
        )


class TestSharedGuardAcrossPaths:
    """⚠️ The typed and voice paths must refuse identically (36 D4).

    Both defects below were found by adversarial review, not by the
    original tests, because nothing here exercised the voice path at all.
    """

    def test_a_shared_substring_does_not_corroborate_either_goal(
        self, conn: sqlite3.Connection
    ):
        """Two Goals whose names share a word are not disambiguated by
        that word. "house" matches "House Down Payment" AND "House
        Renovation Fund", so it identifies neither -- but a corroboration
        check that only compares against the *picked* Goal returns True
        and writes to whichever one the classifier guessed."""
        _measured_goal(
            conn, name="House Down Payment", start=0, target=5000000,
            measure_kind=MeasureKind.SUM, unit=Unit.USD,
        )
        wrong_id = _measured_goal(
            conn, name="House Renovation Fund", start=0, target=2000000,
            measure_kind=MeasureKind.SUM, unit=Unit.USD,
        )

        before = conn.execute("SELECT COUNT(*) c FROM goal_reading").fetchone()["c"]
        op = ReadingOperation(
            goal_id=wrong_id, amount=50000, occurred_on="2026-09-18", goal_name="house"
        )
        result = execute_operations(conn, [op], date(2026, 9, 18))

        assert len(result.questions) == 1, "a word matching both Goals must ask"
        assert result.receipts == []
        assert conn.execute("SELECT COUNT(*) c FROM goal_reading").fetchone()["c"] == before

    def test_voice_never_proposes_what_typed_capture_would_refuse(
        self, conn: sqlite3.Connection
    ):
        """The voice builder must refuse exactly when `_execute_reading`
        would ask. It previously proposed a confident prompt naming the
        name-matched Goal while the operation still carried the
        classifier's original goal_id -- so tapping ✅ wrote nothing and
        asked again."""
        from bot_ops.execute_voice import build_voice_reading_confirmation
        from bot_ops.execute_writes import _execute_reading

        _measured_goal(
            conn, name="Monthly saving Fund", start=0, target=50000,
            measure_kind=MeasureKind.SUM, unit=Unit.USD,
        )
        debt_id = _measured_goal(
            conn, name="Clear the credit card", start=50000, target=0,
            measure_kind=MeasureKind.LEVEL, unit=Unit.USD,
        )

        # classifier picked the debt Goal; the message named the other one
        op = ReadingOperation(
            goal_id=debt_id, amount=50000, occurred_on="2026-09-18", goal_name="Monthly saving"
        )

        assert build_voice_reading_confirmation(conn, op, "put $500 into savings") is None
        assert isinstance(_execute_reading(conn, op, date(2026, 9, 18)), Question)

    def test_voice_still_proposes_when_the_goal_is_certain(
        self, conn: sqlite3.Connection
    ):
        """The refusal must not swallow the unambiguous case -- otherwise
        voice Readings stop working entirely."""
        from bot_ops.execute_voice import build_voice_reading_confirmation

        goal_id = _measured_goal(
            conn, name="Lose weight", start=2000, target=1800,
            measure_kind=MeasureKind.LEVEL, unit=Unit.POUNDS,
        )
        op = ReadingOperation(
            goal_id=goal_id, amount=1950, occurred_on="2026-09-18", goal_name="weight"
        )
        confirmation = build_voice_reading_confirmation(conn, op, "weight 195")
        assert confirmation is not None
        assert "Lose weight" in confirmation.prompt_text
