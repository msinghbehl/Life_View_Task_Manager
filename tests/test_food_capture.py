"""Ticket 34's integration half: classifier -> execute -> confirm/decline
for food capture. `tests/test_food.py` proves `core.food`'s own rules
(rounding, D1's structural no-food_id guarantee, D2's silent skip through
the real caller); this module proves the parts that only exist once the
classifier and `bot_ops.execute_food` are wired together:

- "I ate 2 eggs" resolves and writes two Entries against the right
  Allowances (validation gate).
- An unknown food writes nothing before a ✅; declining leaves no Entry
  AND no food row (D4).
- Confirming an unknown food writes the Entries and caches the food, and
  the next mention performs NO lookup -- asserted against the model call
  count, not merely "it worked" (validation gate).
- A KNOWN food arriving by voice still confirms (ticket 33's rule,
  unchanged by D4) -- proven so this integration cannot silently bypass
  it the way the original voice-completion bug once did.
- The classifier itself can emit and parse a "food" operation.
"""
from __future__ import annotations

import json
from datetime import date

import pytest

from bot_ops.classifier_parse import parse_response
from bot_ops.classifier_prompt import build_prompt, load_context
from bot_ops.execute import confirm_operation, decline_operation, execute_operations
from bot_ops.operations import FoodLookupProposal, FoodOperation
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.areas import list_live_areas
from core.food import create_food, list_live_foods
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


class _CountingLookupModel:
    """A food-lookup model double -- always returns the same nutrition
    JSON, and counts how many times it was called so a test can assert
    "the cache actually prevented a second lookup," not merely "the
    second capture still worked" (the two are different claims; the
    weaker one would pass even with caching removed, since a repeated
    lookup would just look the food up again and still succeed)."""

    def __init__(self, portion: str = "1 medium banana", calories: int = 105, protein_mg: int = 1200):
        self.calls = 0
        self._payload = json.dumps({"portion": portion, "calories": calories, "protein_mg": protein_mg})

    def __call__(self, prompt: str) -> str:
        self.calls += 1
        return self._payload


@pytest.fixture
def egg(conn) -> int:
    """A food defined so "2 eggs" resolves to EXACTLY the validation
    gate's own numbers (140 cal / 12 g total) -- 70 cal / 6000 mg protein
    per egg."""
    return create_food(conn, name="Egg", portion="1 large", calories=70, protein_mg=6000, aliases="eggs")


class TestKnownFoodTypedCapture:
    """Validation gate: "I ate 2 eggs" resolves to 140 cal / 12 g and
    writes two Entries against the right Allowances."""

    def test_two_eggs_writes_two_entries_140_cal_12g(self, conn, egg):
        cal_id = _calories_allowance(conn)
        protein_id = _protein_allowance(conn)
        op = FoodOperation(food_name="eggs", quantity="2", occurred_on="2026-09-01")

        result = execute_operations(conn, [op], date(2026, 9, 1))

        assert len(result.pending) == 0
        assert len(result.questions) == 0
        assert len(result.receipts) == 1, "one Entry per unit (D2), combined into one receipt (D3)"

        rows = conn.execute(
            "SELECT e.amount, e.unit, ea.allowance_id FROM entry_live e "
            "JOIN entry_allowance ea ON ea.entry_id = e.id ORDER BY e.unit"
        ).fetchall()
        by_unit = {row["unit"]: (row["amount"], row["allowance_id"]) for row in rows}
        assert by_unit["CALORIES"] == (140, cal_id)
        assert by_unit["GRAMS"] == (12, protein_id)

    def test_unresolved_food_name_falls_through_to_unknown_gate(self, conn, egg):
        """A name that matches nothing (not even loosely) is treated as
        unknown, never silently dropped or written as zero."""
        _calories_allowance(conn)
        model = _CountingLookupModel(portion="1 slice", calories=80, protein_mg=3000)
        op = FoodOperation(food_name="pizza", quantity="1", occurred_on="2026-09-01")

        result = execute_operations(conn, [op], date(2026, 9, 1), call_model=model)

        assert len(result.pending) == 1
        assert isinstance(result.pending[0].operation, FoodLookupProposal)
        assert model.calls == 1


class TestPartialResolution:
    """D2: when only one unit is tracked, skip the other silently -- no
    error, no Question -- proven through the real caller
    (`bot_ops.execute_food`), not merely by inspecting
    `resolve_food_to_entries`'s return value (that's
    `tests/test_food.py`'s job)."""

    def test_only_calories_live_logs_calories_and_skips_protein(self, conn, egg):
        cal_id = _calories_allowance(conn)
        # Deliberately no GRAMS/Protein Allowance created.

        op = FoodOperation(food_name="egg", quantity="2", occurred_on="2026-09-01")
        result = execute_operations(conn, [op], date(2026, 9, 1))

        assert len(result.questions) == 0, "an untracked unit must never raise/ask, only skip"
        entries = conn.execute("SELECT amount, unit FROM entry_live").fetchall()
        assert len(entries) == 1, f"expected exactly one Entry (Calories only), got {len(entries)}"
        assert entries[0]["unit"] == "CALORIES"
        assert entries[0]["amount"] == 140  # 2 eggs * 70 cal
        assert conn.execute(
            "SELECT allowance_id FROM entry_allowance"
        ).fetchone()["allowance_id"] == cal_id


class TestUnknownFoodGate:
    """D4: an unknown food is proposed via one lookup, never written on
    the model's say-so; a ✅ writes and caches, a ❌ writes and stores
    nothing."""

    def test_writes_nothing_before_confirmation(self, conn):
        _calories_allowance(conn)
        _protein_allowance(conn)
        model = _CountingLookupModel()
        op = FoodOperation(food_name="banana", quantity="1", occurred_on="2026-09-01")

        result = execute_operations(conn, [op], date(2026, 9, 1), call_model=model)

        assert len(result.pending) == 1
        assert len(result.receipts) == 0
        assert model.calls == 1, "the gate performs exactly one lookup, not zero"
        assert conn.execute("SELECT COUNT(*) c FROM entry_live").fetchone()["c"] == 0
        assert conn.execute("SELECT COUNT(*) c FROM food_live").fetchone()["c"] == 0

    def test_declining_leaves_no_entry_and_no_food_row(self, conn):
        _calories_allowance(conn)
        _protein_allowance(conn)
        model = _CountingLookupModel()
        op = FoodOperation(food_name="banana", quantity="1", occurred_on="2026-09-01")
        result = execute_operations(conn, [op], date(2026, 9, 1), call_model=model)
        proposal = result.pending[0].operation

        message = decline_operation(proposal)

        assert "Cancelled" in message
        assert conn.execute("SELECT COUNT(*) c FROM entry_live").fetchone()["c"] == 0
        assert conn.execute("SELECT COUNT(*) c FROM food_live").fetchone()["c"] == 0

    def test_confirming_writes_entries_and_caches_food(self, conn):
        cal_id = _calories_allowance(conn)
        protein_id = _protein_allowance(conn)
        model = _CountingLookupModel(portion="1 medium banana", calories=105, protein_mg=1200)
        op = FoodOperation(food_name="banana", quantity="1", occurred_on="2026-09-01")
        result = execute_operations(conn, [op], date(2026, 9, 1), call_model=model)
        proposal = result.pending[0].operation

        receipt = confirm_operation(conn, proposal, date(2026, 9, 1))

        assert "Entry #" in receipt.text
        rows = conn.execute(
            "SELECT e.amount, e.unit, ea.allowance_id FROM entry_live e "
            "JOIN entry_allowance ea ON ea.entry_id = e.id ORDER BY e.unit"
        ).fetchall()
        by_unit = {row["unit"]: (row["amount"], row["allowance_id"]) for row in rows}
        assert by_unit["CALORIES"] == (105, cal_id)
        assert by_unit["GRAMS"] == (1, protein_id)  # 1200mg -> 1.2g -> round_half_up -> 1

        foods = list_live_foods(conn)
        assert len(foods) == 1
        assert foods[0]["name"] == "banana"
        assert foods[0]["portion"] == "1 medium banana"

    def test_next_mention_of_cached_food_performs_no_lookup(self, conn):
        """Validation gate: "the next mention performs NO lookup" --
        asserted against the model's own call counter, the only way to
        actually prove a lookup was skipped rather than merely
        succeeding again."""
        _calories_allowance(conn)
        _protein_allowance(conn)
        model = _CountingLookupModel(portion="1 medium banana", calories=105, protein_mg=1200)

        first = execute_operations(
            conn, [FoodOperation(food_name="banana", quantity="1", occurred_on="2026-09-01")],
            date(2026, 9, 1), call_model=model,
        )
        confirm_operation(conn, first.pending[0].operation, date(2026, 9, 1))
        assert model.calls == 1

        second = execute_operations(
            conn, [FoodOperation(food_name="banana", quantity="1", occurred_on="2026-09-02")],
            date(2026, 9, 2), call_model=model,
        )

        assert model.calls == 1, "a cached food must perform NO second lookup"
        assert len(second.pending) == 0
        assert len(second.receipts) == 1, "combined into one receipt (D3)"

    def test_case_insensitive_second_mention_still_hits_cache(self, conn):
        """`core.food.lookup_by_name_or_alias` matches case-insensitively
        (D6) -- confirmed here through the real caller, so a
        differently-cased second mention ("Greek Yogurt" vs "greek
        yogurt") is exactly as cache-hit as an identical one."""
        _calories_allowance(conn)
        model = _CountingLookupModel(portion="1 cup", calories=150, protein_mg=20000)
        first = execute_operations(
            conn, [FoodOperation(food_name="greek yogurt", quantity="1", occurred_on="2026-09-01")],
            date(2026, 9, 1), call_model=model,
        )
        confirm_operation(conn, first.pending[0].operation, date(2026, 9, 1))
        assert model.calls == 1

        second = execute_operations(
            conn, [FoodOperation(food_name="Greek Yogurt", quantity="1", occurred_on="2026-09-02")],
            date(2026, 9, 2), call_model=model,
        )

        assert model.calls == 1, "a differently-cased mention must still hit the cache"
        assert len(second.pending) == 0


class TestVoiceKnownFoodStillConfirms:
    """D4's own warning: 'A known food arriving by VOICE still confirms
    (ticket 33) -- that rule is unchanged and not re-litigated here.' A
    regression here would look exactly like the original ticket-33 voice
    bug: a spoken capture landing immediately with no ✅ at all."""

    def test_produces_confirmation_not_immediate_write(self, conn, egg):
        _calories_allowance(conn)
        _protein_allowance(conn)
        op = FoodOperation(food_name="egg", quantity="2", occurred_on="2026-09-01")

        result = execute_operations(
            conn, [op], date(2026, 9, 1), from_voice=True, transcript="ate two eggs"
        )

        assert len(result.pending) == 1
        assert len(result.receipts) == 0
        assert conn.execute("SELECT COUNT(*) c FROM entry_live").fetchone()["c"] == 0

    def test_confirming_voice_known_food_writes_the_same_entries(self, conn, egg):
        cal_id = _calories_allowance(conn)
        protein_id = _protein_allowance(conn)
        op = FoodOperation(food_name="egg", quantity="2", occurred_on="2026-09-01")
        result = execute_operations(
            conn, [op], date(2026, 9, 1), from_voice=True, transcript="ate two eggs"
        )
        pending_op = result.pending[0].operation

        confirm_operation(conn, pending_op, date(2026, 9, 1))

        rows = conn.execute(
            "SELECT e.amount, e.unit, ea.allowance_id FROM entry_live e "
            "JOIN entry_allowance ea ON ea.entry_id = e.id ORDER BY e.unit"
        ).fetchall()
        by_unit = {row["unit"]: (row["amount"], row["allowance_id"]) for row in rows}
        assert by_unit["CALORIES"] == (140, cal_id)
        assert by_unit["GRAMS"] == (12, protein_id)

    def test_declining_voice_known_food_leaves_no_row(self, conn, egg):
        _calories_allowance(conn)
        op = FoodOperation(food_name="egg", quantity="2", occurred_on="2026-09-01")
        result = execute_operations(
            conn, [op], date(2026, 9, 1), from_voice=True, transcript="ate two eggs"
        )
        pending_op = result.pending[0].operation

        message = decline_operation(pending_op)

        assert "Cancelled" in message
        assert conn.execute("SELECT COUNT(*) c FROM entry_live").fetchone()["c"] == 0


class TestClassifierFoodOperations:
    """The classifier can describe and parse a "food" operation -- the
    other half of the seam (`bot_ops.execute_food` is proven above
    assuming an already-parsed `FoodOperation`)."""

    def test_prompt_documents_the_food_operation_type(self, conn):
        context = load_context(conn)
        prompt = build_prompt(context, "I ate a banana", date(2026, 9, 1))
        assert '"food"' in prompt
        assert "food_name" in prompt
        assert "NEVER estimate or invent calories" in prompt

    def test_parses_a_food_operation_from_the_models_json(self, conn):
        context = load_context(conn)
        raw = json.dumps({
            "operations": [
                {"type": "food", "food_name": "banana", "quantity": "2", "occurred_on": "2026-09-01"}
            ]
        })

        ops = parse_response(context, raw)

        assert len(ops) == 1
        assert isinstance(ops[0], FoodOperation)
        assert ops[0].food_name == "banana"
        assert ops[0].quantity == "2"
        assert ops[0].occurred_on == "2026-09-01"

    def test_rejects_a_non_positive_quantity(self, conn):
        context = load_context(conn)
        raw = json.dumps({
            "operations": [
                {"type": "food", "food_name": "banana", "quantity": "0", "occurred_on": "2026-09-01"}
            ]
        })

        with pytest.raises(ValueError, match="must be positive"):
            parse_response(context, raw)

    def test_rejects_an_empty_food_name(self, conn):
        context = load_context(conn)
        raw = json.dumps({
            "operations": [
                {"type": "food", "food_name": "   ", "quantity": "1", "occurred_on": "2026-09-01"}
            ]
        })

        with pytest.raises(ValueError, match="food_name must not be empty"):
            parse_response(context, raw)

    def test_mixed_message_yields_food_and_item_operations(self, conn):
        """"eggs and remember to call the dentist" -> one food operation
        and one item operation, mirroring the existing mixed-message
        tests for entry/completion/item."""
        from bot_ops.operations import ItemOperation

        context = load_context(conn)
        area_id = _area_id(conn)
        raw = json.dumps({
            "operations": [
                {"type": "food", "food_name": "egg", "quantity": "2", "occurred_on": "2026-09-01"},
                {
                    "type": "item", "item_kind": "Task", "body": "call the dentist",
                    "area_id": area_id, "due_date": None,
                },
            ]
        })

        ops = parse_response(context, raw)

        assert len(ops) == 2
        assert isinstance(ops[0], FoodOperation)
        assert isinstance(ops[1], ItemOperation)


class TestVoiceFoodShowsTheVerbatimTranscript:
    """33 D2: the prompt must show what was HEARD beside what will be
    WRITTEN.

    ⚠️ Food's voice confirmations originally rendered `op.food_name` under
    the 🎤 -- the classifier's *interpretation*, not the raw words. That
    defeats the entire purpose: the parse of a mis-heard sentence looks
    perfectly reasonable, so showing only the parse cannot catch a
    transcription error. "eight eggs" heard as "eggs" parses cleanly
    either way; only the verbatim text reveals it.
    """

    def test_known_food_prompt_carries_the_spoken_words(self, conn, egg):
        _calories_allowance(conn)
        _protein_allowance(conn)
        spoken = "yeah so i just had a couple of eggs for breakfast"

        result = execute_operations(
            conn,
            [FoodOperation(food_name="eggs", quantity="2", occurred_on="2026-09-07")],
            date(2026, 9, 7),
            from_voice=True,
            transcript=spoken,
        )

        assert len(result.pending) == 1
        assert spoken in result.pending[0].prompt_text

    def test_unknown_food_prompt_carries_the_spoken_words(self, conn):
        _calories_allowance(conn)
        spoken = "i had one of those chicken burritos at lunch"

        result = execute_operations(
            conn,
            [FoodOperation(food_name="burrito", quantity="1", occurred_on="2026-09-07")],
            date(2026, 9, 7),
            from_voice=True,
            transcript=spoken,
            call_model=lambda _p: '{"portion": "1 burrito", "calories": 650, "protein_mg": 30000}',
        )

        assert len(result.pending) == 1
        assert spoken in result.pending[0].prompt_text
