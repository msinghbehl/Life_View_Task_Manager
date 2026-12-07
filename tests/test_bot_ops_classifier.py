"""Message -> Operation list, with the LLM mocked (04's own testing
decision). Asserts prompt construction (live Areas, live Habit names,
the abstain instruction), retry/failure handling, and that the parsed
Operations are shaped correctly -- never calls a real model."""
from __future__ import annotations

import json
import sqlite3
from datetime import date

from bot_ops.classifier import build_prompt, classify_message, load_context
from bot_ops.operations import (
    ActionOperation,
    CompletionOperation,
    EntryOperation,
    ItemOperation,
    ReadingOperation,
)
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.goals import GoalKind, MeasureKind, create_goal
from core.habits import ScheduleKind, create_habit
from core.units import Unit


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _habit(conn: sqlite3.Connection, name: str) -> int:
    return create_habit(
        conn, _area_id(conn), name, ScheduleKind.WEEKDAY_SET, date(2026, 8, 3),
        weekdays=frozenset(range(7)),
    )


def _allowance(conn: sqlite3.Connection, name: str) -> int:
    return create_allowance(
        conn, _area_id(conn, "Financial"), name, Direction.CAP, AllowancePeriod.MONTH,
        Unit.USD, 5000, date(2026, 8, 1),
    )


def _measured_goal(conn: sqlite3.Connection, name: str) -> int:
    return create_goal(
        conn, _area_id(conn), name, GoalKind.OPEN_ENDED,
        unit=Unit.COUNT, measure_kind=MeasureKind.SUM, start_value=0, target_value=12,
    )


class _CountingModel:
    """A tiny counting mock -- the cost-guard's own instrument. Returns
    each item of `responses` in order; raises `RuntimeError` if called
    more times than `responses` has entries."""

    def __init__(self, responses: list[str | Exception]):
        self._responses = list(responses)
        self.calls: list[str] = []

    def __call__(self, prompt: str) -> str:
        self.calls.append(prompt)
        if not self._responses:
            raise RuntimeError("model called more times than the test configured")
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    @property
    def call_count(self) -> int:
        return len(self.calls)


# ---------------------------------------------------------------------------
# Prompt construction -- runtime injection
# ---------------------------------------------------------------------------


class TestBuildPrompt:
    def test_includes_live_area_labels_and_descriptions(self, conn: sqlite3.Connection):
        context = load_context(conn)
        prompt = build_prompt(context, "test message", date(2026, 8, 10))
        assert "Fitness" in prompt
        assert "Training, movement, nutrition and physical health." in prompt

    def test_excludes_unsorted_from_the_offered_area_list(self, conn: sqlite3.Connection):
        context = load_context(conn)
        assert not any(row["is_unsorted"] for row in context.areas)

    def test_includes_the_abstain_instruction(self, conn: sqlite3.Connection):
        context = load_context(conn)
        prompt = build_prompt(context, "test message", date(2026, 8, 10))
        assert "abstain" in prompt.lower() or "null" in prompt.lower()

    def test_includes_todays_date(self, conn: sqlite3.Connection):
        context = load_context(conn)
        prompt = build_prompt(context, "test message", date(2026, 8, 10))
        assert "2026-08-10" in prompt

    def test_includes_live_habit_names(self, conn: sqlite3.Connection):
        _habit(conn, "Gym")
        context = load_context(conn)
        prompt = build_prompt(context, "test message", date(2026, 8, 10))
        assert "Gym" in prompt

    def test_habit_created_after_module_import_is_injected_with_no_restart(
        self, conn: sqlite3.Connection
    ):
        """Proves runtime injection, not a cached list: the habit is
        created *after* `bot_ops.classifier` was already imported (at
        collection time, well before this test body runs)."""
        _habit(conn, "Freshly Created Habit")
        context = load_context(conn)
        prompt = build_prompt(context, "check off freshly created habit", date(2026, 8, 10))
        assert "Freshly Created Habit" in prompt

    def test_includes_live_allowance_names_and_units(self, conn: sqlite3.Connection):
        _allowance(conn, "Takeaways")
        context = load_context(conn)
        prompt = build_prompt(context, "test message", date(2026, 8, 10))
        assert "Takeaways" in prompt
        assert "USD" in prompt

    def test_includes_live_measured_goal_names(self, conn: sqlite3.Connection):
        _measured_goal(conn, "Read 12 books")
        context = load_context(conn)
        prompt = build_prompt(context, "test message", date(2026, 8, 10))
        assert "Read 12 books" in prompt


# ---------------------------------------------------------------------------
# classify_message -- retry, failure, and the cost guard
# ---------------------------------------------------------------------------


class TestClassifyMessageCostGuard:
    def test_exactly_one_call_on_first_try_success(self, conn: sqlite3.Connection):
        model = _CountingModel([json.dumps({"operations": []})])
        result = classify_message(conn, "nothing much", date(2026, 8, 10), model)

        assert model.call_count == 1
        assert result is not None
        assert result.operations == []

    def test_two_failures_hold_as_unclassified_with_exactly_two_calls(self, conn: sqlite3.Connection):
        model = _CountingModel(["not json at all", "still not json"])
        result = classify_message(conn, "garbled thought", date(2026, 8, 10), model)

        assert model.call_count == 2
        assert result is None

    def test_one_unreachable_attempt_then_success_still_returns(self, conn: sqlite3.Connection):
        model = _CountingModel([ConnectionError("model unreachable"), json.dumps({"operations": []})])
        result = classify_message(conn, "hi", date(2026, 8, 10), model)

        assert model.call_count == 2
        assert result is not None

    def test_two_unreachable_attempts_hold_as_unclassified(self, conn: sqlite3.Connection):
        model = _CountingModel([ConnectionError("down"), ConnectionError("still down")])
        result = classify_message(conn, "hi", date(2026, 8, 10), model)

        assert model.call_count == 2
        assert result is None


# ---------------------------------------------------------------------------
# Parsing -- the mixed-message test, and Reading-vs-Entry
# ---------------------------------------------------------------------------


class TestClassifyMessageParsing:
    def test_mixed_message_yields_completion_entry_and_item(self, conn: sqlite3.Connection):
        habit_id = _habit(conn, "Gym")
        takeaways_id = _allowance(conn, "Takeaways")
        personal_id = _area_id(conn, "Personal")

        raw = json.dumps(
            {
                "operations": [
                    {"type": "completion", "habit_id": habit_id, "habit_name": "Gym", "completed_on": "2026-08-10"},
                    {
                        "type": "entry", "amount": "12.00", "unit": "USD",
                        "occurred_on": "2026-08-10", "allowance_ids": [takeaways_id],
                    },
                    {
                        "type": "item", "item_kind": "Task", "body": "call the dentist",
                        "area_id": personal_id, "due_date": "2026-08-14",
                    },
                ]
            }
        )
        model = _CountingModel([raw])
        result = classify_message(conn, "gym done, $12 on lunch, call the dentist friday", date(2026, 8, 10), model)

        assert result is not None
        assert len(result.operations) == 3
        kinds = [type(op) for op in result.operations]
        assert kinds == [CompletionOperation, EntryOperation, ItemOperation]

        completion, entry, item = result.operations
        assert completion.habit_id == habit_id
        assert entry.allowance_ids == (takeaways_id,)
        assert entry.amount == 1200
        assert item.body == "call the dentist"
        assert item.due_date == "2026-08-14"

    def test_500_into_savings_yields_two_operations_not_one(self, conn: sqlite3.Connection):
        savings_id = _allowance(conn, "Monthly saving")
        goal_id = _measured_goal(conn, "Emergency fund")

        raw = json.dumps(
            {
                "operations": [
                    {
                        "type": "entry", "amount": "500.00", "unit": "USD",
                        "occurred_on": "2026-08-10", "allowance_ids": [savings_id],
                    },
                    {"type": "reading", "goal_id": goal_id, "amount": "500", "occurred_on": "2026-08-10"},
                ]
            }
        )
        model = _CountingModel([raw])
        result = classify_message(conn, "$500 into savings", date(2026, 8, 10), model)

        assert result is not None
        assert len(result.operations) == 2
        entry, reading = result.operations
        assert isinstance(entry, EntryOperation)
        assert isinstance(reading, ReadingOperation)
        assert entry.amount == 50000
        assert reading.amount == 500
        assert reading.goal_id == goal_id

    def test_ambiguous_entry_parses_with_empty_allowance_ids_and_candidates(self, conn: sqlite3.Connection):
        _allowance(conn, "Frivolous")
        _allowance(conn, "Takeaways")
        raw = json.dumps(
            {
                "operations": [
                    {
                        "type": "entry", "amount": "12.00", "unit": "USD",
                        "occurred_on": "2026-08-10", "allowance_ids": [],
                        "candidate_names": ["Frivolous", "Takeaways"],
                    }
                ]
            }
        )
        model = _CountingModel([raw])
        result = classify_message(conn, "$12 on lunch", date(2026, 8, 10), model)

        assert result is not None
        entry = result.operations[0]
        assert entry.allowance_ids == ()
        assert entry.candidate_names == ("Frivolous", "Takeaways")

    def test_abstained_area_parses_as_none(self, conn: sqlite3.Connection):
        raw = json.dumps(
            {"operations": [{"type": "item", "item_kind": "Note", "body": "vague thought", "area_id": None}]}
        )
        model = _CountingModel([raw])
        result = classify_message(conn, "vague thought", date(2026, 8, 10), model)

        assert result is not None
        item = result.operations[0]
        assert item.area_id is None

    def test_unresolved_habit_name_parses_with_none_id(self, conn: sqlite3.Connection):
        raw = json.dumps(
            {"operations": [{"type": "completion", "habit_id": None, "habit_name": "did the thing", "completed_on": "2026-08-10"}]}
        )
        model = _CountingModel([raw])
        result = classify_message(conn, "did the thing today", date(2026, 8, 10), model)

        assert result is not None
        completion = result.operations[0]
        assert completion.habit_id is None
        assert completion.habit_name == "did the thing"

    def test_action_operation_parses_the_id_prefix(self, conn: sqlite3.Connection):
        habit_id = _habit(conn, "Gym")
        raw = json.dumps(
            {"operations": [{"type": "action", "verb": "done", "ref": f"H{habit_id}"}]}
        )
        model = _CountingModel([raw])
        result = classify_message(conn, f"done H{habit_id}", date(2026, 8, 10), model)

        assert result is not None
        action = result.operations[0]
        assert isinstance(action, ActionOperation)
        assert action.ref.id == habit_id

    def test_bad_area_id_off_the_live_list_triggers_a_retry(self, conn: sqlite3.Connection):
        raw_bad = json.dumps(
            {"operations": [{"type": "item", "item_kind": "Task", "body": "x", "area_id": 999_999}]}
        )
        raw_good = json.dumps({"operations": []})
        model = _CountingModel([raw_bad, raw_good])
        result = classify_message(conn, "x", date(2026, 8, 10), model)

        assert model.call_count == 2
        assert result is not None

    def test_unknown_operation_type_triggers_a_retry(self, conn: sqlite3.Connection):
        raw_bad = json.dumps({"operations": [{"type": "mystery"}]})
        raw_good = json.dumps({"operations": []})
        model = _CountingModel([raw_bad, raw_good])
        result = classify_message(conn, "x", date(2026, 8, 10), model)

        assert model.call_count == 2
        assert result is not None
