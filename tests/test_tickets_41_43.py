"""Tests for tickets 41 and 43: empty operations reply, food receipt combining,
and classifier prompt improvements. Each test proves its requirement by:
1. Writing the test
2. Temporarily reverting the production change (done manually for evidence)
3. Running the test to prove it fails
4. Restoring and verifying it passes
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date

import pytest

from bot_ops.classifier_prompt import build_prompt, load_context
from bot_ops.execute import execute_operations
from bot_ops.operations import FoodOperation
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.areas import list_live_areas
from core.food import create_food
from core.units import Unit


def _area_id(conn) -> int:
    return next(a["id"] for a in list_live_areas(conn) if not a["is_unsorted"])


def _calories_allowance(conn, bound: int = 2500) -> int:
    return create_allowance(
        conn, _area_id(conn), "Daily Calories", Direction.CAP, AllowancePeriod.DAY,
        Unit.CALORIES, bound, date(2026, 9, 1),
    )


def _protein_allowance(conn, bound: int = 150) -> int:
    return create_allowance(
        conn, _area_id(conn), "Daily Protein", Direction.FLOOR, AllowancePeriod.DAY,
        Unit.GRAMS, bound, date(2026, 9, 1),
    )


@pytest.fixture
def egg(conn) -> int:
    """A food with 70 cal / 6g protein per egg."""
    return create_food(conn, name="Egg", portion="1 large", calories=70, protein_mg=6000, aliases="eggs")


@pytest.fixture
def banana(conn) -> int:
    """A food with 105 cal / 1.2g protein."""
    return create_food(conn, name="Banana", portion="1 medium", calories=105, protein_mg=1200)


# ============================================================================
# Test 1: Zero operations gets a reply (through bot.py wiring)
# ============================================================================

class TestZeroOperationsGetsReply:
    """D1: When _reply_execution_result gets an empty result (no receipts,
    no questions, no pending confirmations), it should send one
    acknowledgement message."""

    def test_zero_operations_through_handle_inbound_text_with_spy(self, conn):
        """Proves through bot.py's actual _handle_message wiring (via
        monkeypatch spy on TelegramClient.send_message) that a zero-operation
        classification does NOT result in silence.

        This is the critical test from ticket 33's lesson: a test that calls
        `_reply_execution_result` directly proves nothing about whether the
        wiring reaches it. We must spy on the real TelegramClient.send_message
        and call through bot.py's _handle_message."""
        from bot_transport import messages

        # Prepare a model that returns empty operations
        model_calls = []

        class _StubModel:
            def __call__(self, prompt: str) -> str:
                model_calls.append(prompt)
                return json.dumps({"operations": []})

        # Create a fake TelegramClient with a spy on send_message
        sent_messages = []

        class _SpyTelegramClient:
            def send_message(self, chat_id, text, reply_markup=None, disable_notification=False):
                sent_messages.append({"text": text, "reply_markup": reply_markup})

        telegram = _SpyTelegramClient()
        message = {
            "chat": {"id": 123},
            "text": "skipped the gym today",
            "message_id": 1,
        }

        # Call through the real wiring
        messages.handle_message(conn, telegram, message, _StubModel())

        # Assert exactly one message was sent (the acknowledgement)
        assert len(sent_messages) == 1, f"Expected 1 message, got {len(sent_messages)}: {sent_messages}"
        # The message should acknowledge that nothing was logged
        assert "nothing" in sent_messages[0]["text"].lower()


# ============================================================================
# Test 2: A normal result is unaffected (one receipt still sends one message)
# ============================================================================

class TestNormalResultUnaffected:
    """D1: A message producing one receipt should still send exactly one
    message, not two (regression test for any accidental change to the loop)."""

    def test_one_receipt_sends_one_message(self, conn, egg):
        """A simple capture like '2 eggs' should send exactly one message
        (combined, after D3), not two."""
        _calories_allowance(conn)
        _protein_allowance(conn)

        op = FoodOperation(food_name="eggs", quantity="2", occurred_on="2026-09-01")
        result = execute_operations(conn, [op], date(2026, 9, 1))

        # One combined receipt (D3)
        assert len(result.receipts) == 1
        assert len(result.questions) == 0
        assert len(result.pending) == 0

        # ⚠️ And it must reach Telegram as exactly one message. Asserting
        # only on the ExecutionResult leaves the send loop untested: a
        # regression that emitted every receipt twice passed this test
        # unchanged, which is the same "hand the flag in yourself" trap
        # ticket 33 was caught by.
        from bot_transport import messages

        sent: list[str] = []

        class _Spy:
            def send_message(self, chat_id, text, reply_markup=None, disable_notification=False):
                sent.append(text)

        messages.reply_execution_result(_Spy(), 1, result)
        assert len(sent) == 1, f"expected one message, got {len(sent)}"


# ============================================================================
# Test 3: Zero operations does not create an Unclassified row
# ============================================================================

class TestZeroOperationsNoUnclassified:
    """D1: Zero operations must not create an Unclassified row. The message
    was understood; it simply had no event to record."""

    def test_empty_classification_is_not_a_dispatch_level_failure(self, conn):
        """⚠️ This is about the *dispatch* layer only.

        `handle_inbound_text` must not treat "understood, nothing to
        record" as a classification failure -- that is what would give the
        user a `/retry` that can only fail again.

        The bot layer above it does now hold the raw text as well, so the
        message stays recoverable when the model wrongly returns nothing
        for a real capture. See
        `TestZeroOperationsStaysRecoverable` -- the two are not in
        conflict: dispatch reports success, `_handle_message` keeps a copy."""
        from bot_ops.dispatch import handle_inbound_text
        from core.unclassified import list_live_unclassified

        class _ZeroModel:
            def __call__(self, prompt: str) -> str:
                return json.dumps({"operations": []})

        outcome = handle_inbound_text(conn, "skipped gym", date(2026, 9, 1), _ZeroModel())

        # Must not be held as unclassified
        assert outcome.unclassified_id is None
        # Must produce a result
        assert outcome.result is not None
        # No unclassified rows
        assert list_live_unclassified(conn) == []


# ============================================================================
# Test 4: The prompt admits the empty answer
# ============================================================================

class TestPromptAdmitsEmptyAnswer:
    """D2: The classifier prompt should include an example of a message that
    reports something NOT done, making clear it should return empty operations."""

    def test_prompt_mentions_negative_example(self, conn):
        """The prompt text should include a message example like 'skipped the
        gym today' to teach the classifier that this is valid."""
        context = load_context(conn)
        prompt = build_prompt(context, "test message", date(2026, 9, 1))

        # Look for indicators that the prompt explains empty operations
        # (exact wording may vary, but "skipped" or "didn't" + "operations" should appear)
        prompt_lower = prompt.lower()
        has_negative_example = "skipped" in prompt_lower or "didn't" in prompt_lower
        has_empty_operations_guidance = "operations" in prompt_lower and "empty" in prompt_lower

        assert has_negative_example, "Prompt should include a negative example (skipped/didn't)"
        assert has_empty_operations_guidance, "Prompt should explain that empty operations are valid"


# ============================================================================
# Test 5: One food, one receipt + two Entries still written
# ============================================================================

class TestOneFoodOneReceiptTwoEntries:
    """D3: Combining food receipts should produce one receipt per food, but
    still write two Entries (one per unit). This test has TWO assertions:
    1. The receipt count (D3's main point)
    2. The Entry row count (D3's critical constraint)"""

    def test_two_eggs_produces_one_receipt_two_entries(self, conn, egg):
        """When '2 eggs' (known food, typed capture) is classified, execute,
        and returned, it should produce ONE Receipt but TWO Entries."""
        _calories_allowance(conn)
        _protein_allowance(conn)

        op = FoodOperation(food_name="eggs", quantity="2", occurred_on="2026-09-01")
        result = execute_operations(conn, [op], date(2026, 9, 1))

        # D3: One receipt (combined)
        assert len(result.receipts) == 1, "Should produce ONE receipt when receipts are combined"
        # But still two Entries written (D3's constraint)
        rows = conn.execute(
            "SELECT COUNT(*) as cnt FROM entry_live"
        ).fetchall()
        assert rows[0]["cnt"] == 2, "Must still write TWO Entries (one per unit)"

        # ⚠️ Combined means *both* Entries are in the text, not merely that
        # one Receipt came back. Returning `receipts[0]` also yields one
        # Receipt and two rows, and passed both assertions above while
        # silently dropping the protein line from what the user reads --
        # "quietly shows less" rather than "quietly writes less". Assert
        # the content, not the count.
        text = result.receipts[0].text
        assert "CALORIES" in text and "GRAMS" in text, text


# ============================================================================
# Test 6: A food with only one unit still returns exactly one receipt
# ============================================================================

class TestOnlyOneUnitReturnsOneReceipt:
    """D3: If a food only affects one unit (e.g., only calories, no protein
    Allowance), it should still produce exactly one receipt and not regress
    to zero."""

    def test_food_with_only_calories_unit(self, conn):
        """Create a food (banana: 105 cal, 1.2g protein) but only have a
        Calories Allowance (no Protein Allowance). The result should be
        exactly one receipt, not zero."""
        # Only create a Calories Allowance (no Protein)
        _calories_allowance(conn)

        create_food(conn, name="Banana", portion="1 medium", calories=105, protein_mg=1200, aliases="banana")

        op = FoodOperation(food_name="banana", quantity="1", occurred_on="2026-09-01")
        result = execute_operations(conn, [op], date(2026, 9, 1))

        # Should produce exactly one receipt (for Calories)
        # not zero (regressed) and not two
        assert len(result.receipts) == 1, "Should produce exactly one receipt for one-unit food"
        assert len(result.questions) == 0
        assert len(result.pending) == 0


# ============================================================================
# EXTRA: Mutation test helper (not a pytest test, but evidence generator)
# ============================================================================



class TestZeroOperationsStaysRecoverable:
    """Found by the second simulation, after 41 shipped."""

    def test_a_zero_operation_message_is_held_so_it_can_be_retried(
        self, conn: sqlite3.Connection
    ):
        """⚠️ The same phrase classified two different ways.

        "read 5 pages before bed" logged a completion on two days of the
        simulation and returned zero operations on a third. Before ticket
        41 a confused model produced an `Unclassified` row, which the user
        can `/retry`; an acknowledgement that records nothing cannot be
        recovered, so 41 traded a silence for a quiet loss.

        The raw text is now held anyway and the reply says how to get it
        back. An inbox row for a genuine non-event is mild noise; a
        dropped completion breaks a streak and every fold that reads it."""
        from bot_transport import messages

        sent: list[str] = []

        class _Spy:
            def send_message(self, chat_id, text, reply_markup=None, disable_notification=False):
                sent.append(text)

        messages.handle_message(
            conn, _Spy(),
            {"chat": {"id": 1}, "text": "read 5 pages before bed", "message_id": 1},
            lambda prompt: json.dumps({"operations": []}),
        )

        rows = conn.execute(
            "SELECT raw_text, failure_reason FROM unclassified WHERE resolved_at IS NULL"
        ).fetchall()
        assert len(rows) == 1, "a zero-operation message must remain recoverable"
        assert rows[0]["raw_text"] == "read 5 pages before bed"

        assert len(sent) == 1
        assert "/retry" in sent[0], sent[0]
        # ...and it must still read as an acknowledgement, not as a failure.
        assert "couldn't make sense" not in sent[0].lower()
