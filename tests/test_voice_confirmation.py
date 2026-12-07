"""Voice-originated write confirmation gates (ticket 33). Every write from
voice waits for a ✅ confirmation, with the prompt showing both the verbatim
transcript and what will be written.

This test module covers:
- Voice writes produce confirmations instead of immediate writes (33 D1)
- Confirmations include the transcript and resolved entity (33 D2 & D3)
- Typed writes still land immediately with no prompts (33 validation gate)
- Voice operations with unresolved entities still ask Questions (33 D)
- Confirming a voice write executes it (and leaves a row)
- Declining a voice write leaves no row (33 validation gate)
"""
from __future__ import annotations

import sqlite3
from datetime import date

from bot_ops.execute import confirm_operation, decline_operation, execute_operations
from bot_ops.operations import (
    CompletionOperation,
    EntryOperation,
    ItemOperation,
    ReadingOperation,
)
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.areas import get_unsorted_area
from core.goals import GoalKind, MeasureKind, create_goal
from core.habits import ScheduleKind, create_habit
from core.items import get_item_or_raise
from core.units import Unit


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _unsorted_id(conn: sqlite3.Connection) -> int:
    return get_unsorted_area(conn)["id"]


def _habit(conn: sqlite3.Connection, name: str = "Gym", start: date = date(2026, 8, 3)) -> int:
    return create_habit(
        conn, _area_id(conn), name, ScheduleKind.WEEKDAY_SET, start,
        weekdays=frozenset(range(7)),
    )


def _allowance(
    conn: sqlite3.Connection, name: str, bound: int = 5000, unit: Unit = Unit.USD
) -> int:
    return create_allowance(
        conn, _area_id(conn, "Financial"), name, Direction.CAP, AllowancePeriod.MONTH,
        unit, bound, date(2026, 8, 1),
    )


def _measured_goal(conn: sqlite3.Connection) -> int:
    return create_goal(
        conn, _area_id(conn), "Read 12 books", GoalKind.OPEN_ENDED,
        unit=Unit.COUNT, measure_kind=MeasureKind.SUM, start_value=0, target_value=12,
    )


# ---------------------------------------------------------------------------
# Voice Entry Confirmations
# ---------------------------------------------------------------------------


class TestVoiceEntry:
    def test_voice_entry_produces_confirmation_not_immediate_write(self, conn: sqlite3.Connection):
        """A voice Entry with resolved allowances produces a confirmation
        prompt rather than an immediate write (33 D1)."""
        allowance_id = _allowance(conn, "Drinks")
        op = EntryOperation(
            amount=2000,  # 20 USD
            unit="USD",
            occurred_on="2026-08-10",
            allowance_ids=(allowance_id,),
        )
        transcript = "spent twenty dollars on drinks"
        result = execute_operations(conn, [op], date(2026, 8, 10), from_voice=True, transcript=transcript)

        assert len(result.pending) == 1
        assert len(result.receipts) == 0
        assert len(result.questions) == 0

        # Check that no Entry was written
        rows = conn.execute("SELECT COUNT(*) as cnt FROM entry_live").fetchone()
        assert rows["cnt"] == 0

    def test_voice_entry_confirmation_prompt_shows_transcript_and_entity(self, conn: sqlite3.Connection):
        """The confirmation prompt includes the verbatim transcript and the
        resolved allowance name and Area (33 D2 & D3)."""
        allowance_id = _allowance(conn, "Drinks", unit=Unit.FLUID_OUNCES, bound=10000)
        op = EntryOperation(
            amount=3000,  # 30 oz
            unit="FLUID_OUNCES",
            occurred_on="2026-08-10",
            allowance_ids=(allowance_id,),
        )
        transcript = "logged thirty ounces of water"
        result = execute_operations(conn, [op], date(2026, 8, 10), from_voice=True, transcript=transcript)

        prompt = result.pending[0].prompt_text
        assert "logged thirty ounces of water" in prompt  # D2: verbatim transcript
        assert "Drinks" in prompt  # D3: resolved allowance name
        assert "Financial" in prompt  # D3: Area

    def test_voice_entry_no_allowances_asks_question_not_confirmation(self, conn: sqlite3.Connection):
        """An Entry with empty allowance_ids asks the existing Question,
        not a confirmation, even when from_voice=True (33 D:
        "An EntryOperation with empty allowance_ids must still produce the
        existing Question, not a confirmation")."""
        op = EntryOperation(
            amount=2000,
            unit="USD",
            occurred_on="2026-08-10",
            allowance_ids=(),
            candidate_names=("Drinks", "Food"),
        )
        transcript = "spent twenty"
        result = execute_operations(conn, [op], date(2026, 8, 10), from_voice=True, transcript=transcript)

        assert len(result.questions) == 1
        assert len(result.pending) == 0
        assert "Allowance" in result.questions[0].text

    def test_confirming_voice_entry_writes_and_shows_remaining(self, conn: sqlite3.Connection):
        """Confirming a voice Entry confirmation writes the Entry and shows
        remaining balance (same receipt as typed)."""
        allowance_id = _allowance(conn, "Drinks", unit=Unit.FLUID_OUNCES, bound=10000)
        op = EntryOperation(
            amount=3000,  # 30 oz
            unit="FLUID_OUNCES",
            occurred_on="2026-08-10",
            allowance_ids=(allowance_id,),
        )
        transcript = "logged thirty ounces of water"
        result = execute_operations(conn, [op], date(2026, 8, 10), from_voice=True, transcript=transcript)

        pending_op = result.pending[0].operation
        receipt = confirm_operation(conn, pending_op, date(2026, 8, 10))

        assert "Entry #" in receipt.text
        assert "Drinks" in receipt.text
        # 10000 - 3000 = 7000 (70 oz remaining)
        assert "7000" in receipt.text or "70" in receipt.text
        assert receipt.entity_table == "entry"

        # Check that the Entry was written
        rows = conn.execute("SELECT COUNT(*) as cnt FROM entry_live").fetchone()
        assert rows["cnt"] == 1

    def test_declining_voice_entry_leaves_no_row(self, conn: sqlite3.Connection):
        """Declining a voice Entry confirmation leaves no row in the
        database (33 validation gate)."""
        allowance_id = _allowance(conn, "Drinks")
        op = EntryOperation(
            amount=2000,
            unit="USD",
            occurred_on="2026-08-10",
            allowance_ids=(allowance_id,),
        )
        transcript = "spent twenty"
        result = execute_operations(conn, [op], date(2026, 8, 10), from_voice=True, transcript=transcript)

        pending_op = result.pending[0].operation
        message = decline_operation(pending_op)
        assert "Cancelled" in message

        # Check that no Entry was written
        rows = conn.execute("SELECT COUNT(*) as cnt FROM entry_live").fetchone()
        assert rows["cnt"] == 0


# ---------------------------------------------------------------------------
# Voice Completion Confirmations
# ---------------------------------------------------------------------------


class TestVoiceCompletion:
    def test_voice_completion_produces_confirmation_not_immediate_write(self, conn: sqlite3.Connection):
        """A voice Completion with a resolved habit produces a confirmation
        prompt rather than an immediate write (33 D1)."""
        habit_id = _habit(conn)
        op = CompletionOperation(
            habit_id=habit_id,
            habit_name="Gym",
            completed_on="2026-08-10",
        )
        transcript = "gym done"
        result = execute_operations(conn, [op], date(2026, 8, 10), from_voice=True, transcript=transcript)

        assert len(result.pending) == 1
        assert len(result.receipts) == 0
        assert len(result.questions) == 0

        # Check that no Completion was written
        rows = conn.execute("SELECT COUNT(*) as cnt FROM habit_completion").fetchone()
        assert rows["cnt"] == 0

    def test_voice_completion_prompt_shows_transcript_and_entity(self, conn: sqlite3.Connection):
        """The confirmation prompt includes the verbatim transcript and the
        resolved Habit name and Area (33 D2 & D3)."""
        habit_id = _habit(conn)
        op = CompletionOperation(
            habit_id=habit_id,
            habit_name="Gym",
            completed_on="2026-08-10",
        )
        transcript = "gym workout done"
        result = execute_operations(conn, [op], date(2026, 8, 10), from_voice=True, transcript=transcript)

        prompt = result.pending[0].prompt_text
        assert "gym workout done" in prompt  # D2: verbatim transcript
        assert "Gym" in prompt  # D3: resolved habit name
        assert "Fitness" in prompt  # D3: Area

    def test_voice_completion_unresolved_habit_asks_question_not_confirmation(self, conn: sqlite3.Connection):
        """A Completion with no resolved habit asks the existing Question,
        not a confirmation, even when from_voice=True."""
        op = CompletionOperation(
            habit_id=None,
            habit_name="Rowing",
            completed_on="2026-08-10",
        )
        transcript = "rowing done"
        result = execute_operations(conn, [op], date(2026, 8, 10), from_voice=True, transcript=transcript)

        assert len(result.questions) == 1
        assert len(result.pending) == 0
        assert "Which habit" in result.questions[0].text

    def test_confirming_voice_completion_writes_and_shows_streak(self, conn: sqlite3.Connection):
        """Confirming a voice Completion confirmation writes the Completion
        and shows streak (same receipt as typed)."""
        habit_id = _habit(conn)
        op = CompletionOperation(
            habit_id=habit_id,
            habit_name="Gym",
            completed_on="2026-08-10",
        )
        transcript = "gym done"
        result = execute_operations(conn, [op], date(2026, 8, 10), from_voice=True, transcript=transcript)

        pending_op = result.pending[0].operation
        receipt = confirm_operation(conn, pending_op, date(2026, 8, 10))

        assert "Gym" in receipt.text
        assert "streak" in receipt.text
        assert receipt.entity_table == "habit_completion"

        # Check that the Completion was written
        rows = conn.execute("SELECT COUNT(*) as cnt FROM habit_completion").fetchone()
        assert rows["cnt"] == 1

    def test_declining_voice_completion_leaves_no_row(self, conn: sqlite3.Connection):
        """Declining a voice Completion confirmation leaves no row in the
        database (33 validation gate)."""
        habit_id = _habit(conn)
        op = CompletionOperation(
            habit_id=habit_id,
            habit_name="Gym",
            completed_on="2026-08-10",
        )
        transcript = "gym done"
        result = execute_operations(conn, [op], date(2026, 8, 10), from_voice=True, transcript=transcript)

        pending_op = result.pending[0].operation
        message = decline_operation(pending_op)
        assert "Cancelled" in message

        # Check that no Completion was written
        rows = conn.execute("SELECT COUNT(*) as cnt FROM habit_completion").fetchone()
        assert rows["cnt"] == 0


# ---------------------------------------------------------------------------
# Voice Reading Confirmations
# ---------------------------------------------------------------------------


class TestVoiceReading:
    def test_voice_reading_produces_confirmation_not_immediate_write(self, conn: sqlite3.Connection):
        """A voice Reading produces a confirmation prompt rather than an
        immediate write (33 D1)."""
        goal_id = _measured_goal(conn)
        op = ReadingOperation(
            goal_id=goal_id,
            amount=3,
            occurred_on="2026-08-10",
        )
        transcript = "read three books"
        result = execute_operations(conn, [op], date(2026, 8, 10), from_voice=True, transcript=transcript)

        assert len(result.pending) == 1
        assert len(result.receipts) == 0
        assert len(result.questions) == 0

        # Check that no Reading was written
        rows = conn.execute("SELECT COUNT(*) as cnt FROM goal_reading").fetchone()
        assert rows["cnt"] == 0

    def test_voice_reading_prompt_shows_transcript_and_entity(self, conn: sqlite3.Connection):
        """The confirmation prompt includes the verbatim transcript and the
        resolved Goal name and Area (33 D2 & D3)."""
        goal_id = _measured_goal(conn)
        op = ReadingOperation(
            goal_id=goal_id,
            amount=3,
            occurred_on="2026-08-10",
        )
        transcript = "read three books"
        result = execute_operations(conn, [op], date(2026, 8, 10), from_voice=True, transcript=transcript)

        prompt = result.pending[0].prompt_text
        assert "read three books" in prompt  # D2: verbatim transcript
        assert "Read 12 books" in prompt  # D3: resolved goal name
        assert "Fitness" in prompt  # D3: Area

    def test_confirming_voice_reading_writes_and_shows_progress(self, conn: sqlite3.Connection):
        """Confirming a voice Reading confirmation writes the Reading and
        shows progress (same receipt as typed)."""
        goal_id = _measured_goal(conn)
        op = ReadingOperation(
            goal_id=goal_id,
            amount=3,
            occurred_on="2026-08-10",
        )
        transcript = "read three books"
        result = execute_operations(conn, [op], date(2026, 8, 10), from_voice=True, transcript=transcript)

        pending_op = result.pending[0].operation
        receipt = confirm_operation(conn, pending_op, date(2026, 8, 10))

        assert "Read 12 books" in receipt.text
        assert "3" in receipt.text  # the amount
        assert receipt.entity_table == "goal_reading"

        # Check that the Reading was written
        rows = conn.execute("SELECT COUNT(*) as cnt FROM goal_reading").fetchone()
        assert rows["cnt"] == 1

    def test_declining_voice_reading_leaves_no_row(self, conn: sqlite3.Connection):
        """Declining a voice Reading confirmation leaves no row in the
        database (33 validation gate)."""
        goal_id = _measured_goal(conn)
        op = ReadingOperation(
            goal_id=goal_id,
            amount=3,
            occurred_on="2026-08-10",
        )
        transcript = "read three books"
        result = execute_operations(conn, [op], date(2026, 8, 10), from_voice=True, transcript=transcript)

        pending_op = result.pending[0].operation
        message = decline_operation(pending_op)
        assert "Cancelled" in message

        # Check that no Reading was written
        rows = conn.execute("SELECT COUNT(*) as cnt FROM goal_reading").fetchone()
        assert rows["cnt"] == 0


# ---------------------------------------------------------------------------
# Voice Item Confirmations
# ---------------------------------------------------------------------------


class TestVoiceItem:
    def test_voice_item_produces_confirmation_not_immediate_write(self, conn: sqlite3.Connection):
        """A voice Item produces a confirmation prompt rather than an
        immediate write (33 D1)."""
        area_id = _area_id(conn, "Personal")
        op = ItemOperation(
            item_kind="Task",
            body="call the dentist",
            area_id=area_id,
        )
        transcript = "call the dentist"
        result = execute_operations(conn, [op], date(2026, 8, 10), from_voice=True, transcript=transcript)

        assert len(result.pending) == 1
        assert len(result.receipts) == 0
        assert len(result.questions) == 0

        # Check that no Item was written
        rows = conn.execute("SELECT COUNT(*) as cnt FROM item_live").fetchone()
        assert rows["cnt"] == 0

    def test_voice_item_prompt_shows_transcript_and_entity(self, conn: sqlite3.Connection):
        """The confirmation prompt includes the verbatim transcript and the
        item text and Area (33 D2 & D3)."""
        area_id = _area_id(conn, "Personal")
        op = ItemOperation(
            item_kind="Task",
            body="call the dentist",
            area_id=area_id,
        )
        transcript = "i need to call the dentist"
        result = execute_operations(conn, [op], date(2026, 8, 10), from_voice=True, transcript=transcript)

        prompt = result.pending[0].prompt_text
        assert "i need to call the dentist" in prompt  # D2: verbatim transcript
        assert "call the dentist" in prompt  # D3: item text
        assert "Personal" in prompt  # D3: Area

    def test_confirming_voice_item_writes_to_area(self, conn: sqlite3.Connection):
        """Confirming a voice Item confirmation writes the Item to the
        specified Area."""
        area_id = _area_id(conn, "Personal")
        op = ItemOperation(
            item_kind="Task",
            body="call the dentist",
            area_id=area_id,
        )
        transcript = "call the dentist"
        result = execute_operations(conn, [op], date(2026, 8, 10), from_voice=True, transcript=transcript)

        pending_op = result.pending[0].operation
        receipt = confirm_operation(conn, pending_op, date(2026, 8, 10))

        assert "call the dentist" in receipt.text
        assert receipt.entity_table == "item"

        # Check that the Item was written to the correct area
        item = get_item_or_raise(conn, receipt.entity_id)
        assert item["area_id"] == area_id

    def test_declining_voice_item_leaves_no_row(self, conn: sqlite3.Connection):
        """Declining a voice Item confirmation leaves no row in the
        database (33 validation gate)."""
        area_id = _area_id(conn, "Personal")
        op = ItemOperation(
            item_kind="Task",
            body="call the dentist",
            area_id=area_id,
        )
        transcript = "call the dentist"
        result = execute_operations(conn, [op], date(2026, 8, 10), from_voice=True, transcript=transcript)

        pending_op = result.pending[0].operation
        message = decline_operation(pending_op)
        assert "Cancelled" in message

        # Check that no Item was written
        rows = conn.execute("SELECT COUNT(*) as cnt FROM item_live").fetchone()
        assert rows["cnt"] == 0


# ---------------------------------------------------------------------------
# Typed Writes Still Land Immediately (33 Validation Gate)
# ---------------------------------------------------------------------------


class TestTypedWritesUnchanged:
    def test_typed_entry_lands_immediately_no_confirmation(self, conn: sqlite3.Connection):
        """A typed Entry (from_voice=False) lands immediately with no
        confirmation prompt, proving the flag does not leak (33 validation
        gate: 'A typed entry/completion still lands immediately, with no
        prompt — proven by a test that would fail if the flag leaked')."""
        allowance_id = _allowance(conn, "Drinks")
        op = EntryOperation(
            amount=2000,
            unit="USD",
            occurred_on="2026-08-10",
            allowance_ids=(allowance_id,),
        )
        # No from_voice flag = typed capture
        result = execute_operations(conn, [op], date(2026, 8, 10), from_voice=False)

        assert len(result.receipts) == 1
        assert len(result.pending) == 0
        assert len(result.questions) == 0

        # Check that the Entry WAS written
        rows = conn.execute("SELECT COUNT(*) as cnt FROM entry_live").fetchone()
        assert rows["cnt"] == 1

    def test_typed_completion_lands_immediately_no_confirmation(self, conn: sqlite3.Connection):
        """A typed Completion (from_voice=False) lands immediately with no
        confirmation prompt."""
        habit_id = _habit(conn)
        op = CompletionOperation(
            habit_id=habit_id,
            habit_name="Gym",
            completed_on="2026-08-10",
        )
        # No from_voice flag = typed capture
        result = execute_operations(conn, [op], date(2026, 8, 10), from_voice=False)

        assert len(result.receipts) == 1
        assert len(result.pending) == 0

        # Check that the Completion WAS written
        rows = conn.execute("SELECT COUNT(*) as cnt FROM habit_completion").fetchone()
        assert rows["cnt"] == 1

    def test_typed_reading_lands_immediately_no_confirmation(self, conn: sqlite3.Connection):
        """A typed Reading (from_voice=False) lands immediately with no
        confirmation prompt."""
        goal_id = _measured_goal(conn)
        op = ReadingOperation(
            goal_id=goal_id,
            amount=3,
            occurred_on="2026-08-10",
        )
        # No from_voice flag = typed capture
        result = execute_operations(conn, [op], date(2026, 8, 10), from_voice=False)

        assert len(result.receipts) == 1
        assert len(result.pending) == 0

        # Check that the Reading WAS written
        rows = conn.execute("SELECT COUNT(*) as cnt FROM goal_reading").fetchone()
        assert rows["cnt"] == 1

    def test_typed_item_lands_immediately_no_confirmation(self, conn: sqlite3.Connection):
        """A typed Item (from_voice=False) lands immediately with no
        confirmation prompt."""
        area_id = _area_id(conn, "Personal")
        op = ItemOperation(
            item_kind="Task",
            body="call the dentist",
            area_id=area_id,
        )
        # No from_voice flag = typed capture
        result = execute_operations(conn, [op], date(2026, 8, 10), from_voice=False)

        assert len(result.receipts) == 1
        assert len(result.pending) == 0

        # Check that the Item WAS written
        rows = conn.execute("SELECT COUNT(*) as cnt FROM item_live").fetchone()
        assert rows["cnt"] == 1


# ---------------------------------------------------------------------------
# Voice Origin Persists Through /retry (Finding 3: bypass fix)
# ---------------------------------------------------------------------------


class TestVoiceRetryConfirmation:
    def test_voice_note_failing_classification_then_retried_still_requires_confirmation(
        self, conn: sqlite3.Connection
    ):
        """When a voice note fails classification and is held as Unclassified,
        a later /retry must still honor the confirmation gate. Finding 3:
        The spec says 'Every write originating from a voice note waits for a
        ✅', with no exception for /retry."""
        import unittest.mock

        from bot_ops.unclassified_ops import retry_unclassified
        from core.unclassified import hold_unclassified

        # Simulate initial classification failure for a voice note
        transcript = "log ten dollars on lunch"
        unclassified_id = hold_unclassified(
            conn,
            transcript,
            failure_reason="first attempt failed",
            from_voice=True,
            transcript=transcript,
        )

        # Now retry with a model that successfully classifies it
        def _mock_classifier(_conn, _text, _today, _model):
            """Mock classifier that returns a simple Entry operation."""
            from bot_ops.classifier import ClassificationResult
            from bot_ops.operations import EntryOperation

            allowance_id = _allowance(conn, "Lunch")
            return ClassificationResult(
                operations=[
                    EntryOperation(
                        amount=1000,
                        unit="USD",
                        occurred_on="2026-08-10",
                        allowance_ids=(allowance_id,),
                    )
                ],
                raw_response="{}",
            )

        # Monkeypatch classify_message to return the mock classification
        from bot_ops import dispatch

        def _mock_classify_message(conn, text, today, call_model):
            return _mock_classifier(conn, text, today, call_model)

        with unittest.mock.patch.object(dispatch, "classify_message", _mock_classify_message):
            outcome = retry_unclassified(conn, unclassified_id, date(2026, 8, 10), lambda _: "{}")

        # The outcome should have a pending confirmation, not an immediate write
        assert outcome.result is not None
        assert len(outcome.result.pending) == 1
        assert len(outcome.result.receipts) == 0

        # Check that no Entry was written
        rows = conn.execute("SELECT COUNT(*) as cnt FROM entry_live").fetchone()
        assert rows["cnt"] == 0


# ---------------------------------------------------------------------------
# Multiple Voice Operations (33 D4: One batch, one prompt per operation)
# ---------------------------------------------------------------------------


class TestMultipleVoiceOperations:
    def test_voice_note_with_three_operations_produces_three_prompts(self, conn: sqlite3.Connection):
        """A single voice note yielding three operations produces three
        separate confirmation prompts (33 D4: 'Each gets its own
        confirmation')."""
        habit_id = _habit(conn)
        allowance_id = _allowance(conn, "Lunch")
        area_id = _area_id(conn, "Personal")

        ops = [
            CompletionOperation(
                habit_id=habit_id,
                habit_name="Gym",
                completed_on="2026-08-10",
            ),
            EntryOperation(
                amount=1200,
                unit="USD",
                occurred_on="2026-08-10",
                allowance_ids=(allowance_id,),
            ),
            ItemOperation(
                item_kind="Task",
                body="call the dentist",
                area_id=area_id,
            ),
        ]
        transcript = "gym done, twelve dollars on lunch, call the dentist"
        result = execute_operations(conn, ops, date(2026, 8, 10), from_voice=True, transcript=transcript)

        assert len(result.pending) == 3
        assert len(result.receipts) == 0
        assert len(result.questions) == 0

        # Check that each confirmation has the same transcript (D4)
        for pending in result.pending:
            assert transcript in pending.prompt_text
