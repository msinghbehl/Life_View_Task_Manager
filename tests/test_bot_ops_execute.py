"""Operations -> writes (04's own testing decision): the seam with NO
model involved at all. Every test constructs a fixed operation list by
hand, as if the classifier had returned it, and asserts the domain
effect and the receipt text.
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from bot_ops.execute import confirm_operation, decline_operation, execute_operations
from bot_ops.ids import EntityRef, EntityTable
from bot_ops.operations import (
    ActionOperation,
    ActionVerb,
    CompletionOperation,
    EntryOperation,
    ItemOperation,
    ReadingOperation,
)
from core.allowance_log import remaining
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.entries import create_entry
from core.goals import GoalKind, MeasureKind, create_goal
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.items import Kind, Status, get_item_or_raise
from core.units import Unit
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _unsorted_id(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE is_unsorted = 1").fetchone()["id"]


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
# ItemOperation
# ---------------------------------------------------------------------------


class TestExecuteItem:
    def test_lands_in_named_area_immediately(self, conn: sqlite3.Connection):
        area_id = _area_id(conn, "Personal")
        op = ItemOperation(item_kind="Task", body="call the dentist", area_id=area_id, due_date="2026-08-14")
        result = execute_operations(conn, [op], date(2026, 8, 10))

        assert len(result.receipts) == 1
        assert result.questions == []
        assert result.pending == []
        assert "call the dentist" in result.receipts[0].text
        assert "Personal" in result.receipts[0].text

        item = get_item_or_raise(conn, result.receipts[0].entity_id)
        assert item["area_id"] == area_id
        assert item["status"] == Status.OPEN.value

    def test_abstained_area_lands_in_unsorted(self, conn: sqlite3.Connection):
        op = ItemOperation(item_kind="Note", body="something vague", area_id=None)
        result = execute_operations(conn, [op], date(2026, 8, 10))

        item = get_item_or_raise(conn, result.receipts[0].entity_id)
        assert item["area_id"] == _unsorted_id(conn)
        assert "Unsorted" in result.receipts[0].text


# ---------------------------------------------------------------------------
# EntryOperation -- the hardest rule
# ---------------------------------------------------------------------------


class TestExecuteEntry:
    def test_resolved_allowance_lands_immediately_with_remaining(self, conn: sqlite3.Connection):
        allowance_id = _allowance(conn, "Takeaways")
        op = EntryOperation(amount=1200, unit="USD", occurred_on="2026-08-10", allowance_ids=(allowance_id,))
        result = execute_operations(conn, [op], date(2026, 8, 10))

        assert len(result.receipts) == 1
        assert result.questions == []
        assert "Takeaways" in result.receipts[0].text
        assert "38.00" in result.receipts[0].text  # 50.00 - 12.00

    def test_zero_resolved_allowances_asks_never_writes(self, conn: sqlite3.Connection):
        # D2: Create allowances so they appear as candidates in the question.
        # The question now dynamically computes candidates instead of using
        # classifier hints, so we need actual allowances to exist (38 D2).
        _allowance(conn, "Frivolous")
        _allowance(conn, "Takeaways")

        op = EntryOperation(
            amount=1200, unit="USD", occurred_on="2026-08-10",
            allowance_ids=(), candidate_names=("Frivolous", "Takeaways"),
        )
        result = execute_operations(conn, [op], date(2026, 8, 10))

        assert result.receipts == []
        assert len(result.questions) == 1
        assert "Frivolous" in result.questions[0].text
        assert "Takeaways" in result.questions[0].text

        assert conn.execute("SELECT COUNT(*) AS n FROM entry").fetchone()["n"] == 0

    def test_named_multiple_allowances_hits_both_fully(self, conn: sqlite3.Connection):
        frivolous_id = _allowance(conn, "Frivolous")
        takeaways_id = _allowance(conn, "Takeaways")
        op = EntryOperation(
            amount=1200, unit="USD", occurred_on="2026-08-10",
            allowance_ids=(frivolous_id, takeaways_id),
        )
        execute_operations(conn, [op], date(2026, 8, 10))

        assert remaining(conn, frivolous_id, date(2026, 8, 10)) == 5000 - 1200
        assert remaining(conn, takeaways_id, date(2026, 8, 10)) == 5000 - 1200

    def test_no_code_path_calls_create_entry_with_empty_allowance_ids(self, conn: sqlite3.Connection, monkeypatch):
        """Direct proof, not just an outcome check: patch `create_entry`
        so it would raise loudly if ever invoked with an empty list, then
        run the ambiguous-Entry path and assert it was never called."""
        calls: list[tuple] = []

        # ⚠️ Patch `bot_ops.execute_writes`, which is where `create_entry` is
        # actually called from -- the four write executors were split out of
        # `bot_ops.execute` to hold that file under the 300-line convention.
        # Patching the old module would now raise `AttributeError` rather
        # than silently pass, which is why this import is worth being exact
        # about: a spy installed on the wrong module proves nothing.
        import bot_ops.execute_writes as writes_mod

        def _spy_create_entry(*args, **kwargs):
            calls.append((args, kwargs))
            raise AssertionError("create_entry must never be called with zero allowances")

        monkeypatch.setattr(writes_mod, "create_entry", _spy_create_entry)

        op = EntryOperation(amount=500, unit="USD", occurred_on="2026-08-10", allowance_ids=())
        result = execute_operations(conn, [op], date(2026, 8, 10))

        assert calls == []
        assert len(result.questions) == 1


# ---------------------------------------------------------------------------
# CompletionOperation
# ---------------------------------------------------------------------------


class TestExecuteCompletion:
    def test_resolved_habit_lands_immediately_with_streak(self, conn: sqlite3.Connection):
        habit_id = _habit(conn)
        op = CompletionOperation(habit_id=habit_id, habit_name="Gym", completed_on="2026-08-03")
        result = execute_operations(conn, [op], date(2026, 8, 4))

        assert len(result.receipts) == 1
        assert "Gym" in result.receipts[0].text
        assert "1" in result.receipts[0].text  # streak of 1

    def test_unresolved_habit_name_asks_never_writes(self, conn: sqlite3.Connection):
        op = CompletionOperation(habit_id=None, habit_name="did the thing", completed_on="2026-08-03")
        result = execute_operations(conn, [op], date(2026, 8, 4))

        assert result.receipts == []
        assert len(result.questions) == 1
        assert "did the thing" in result.questions[0].text
        assert conn.execute("SELECT COUNT(*) AS n FROM habit_completion").fetchone()["n"] == 0

    def test_a_write_that_crosses_a_level_rides_the_receipt(self, conn: sqlite3.Connection):
        """A default-weight (2) daily Habit completion earns 5*2=10 XP
        (see `tests/test_economy_level.py`'s own worked fixture); the
        curve's level-1 boundary is `LEVEL_CURVE_A` (25) XP, so a third
        completion crosses it. The level-up line rides this write's own
        receipt list rather than a separate push (04's own rule)."""
        habit_id = _habit(conn, start=date(2026, 8, 3))
        log_completion(conn, habit_id, date(2026, 8, 3), date(2026, 8, 4), source=Source.SCRIPT)
        log_completion(conn, habit_id, date(2026, 8, 4), date(2026, 8, 5), source=Source.SCRIPT)

        op = CompletionOperation(habit_id=habit_id, habit_name="Gym", completed_on="2026-08-05")
        result = execute_operations(conn, [op], date(2026, 8, 6))

        assert any("Level up" in r.text for r in result.receipts)


# ---------------------------------------------------------------------------
# ReadingOperation
# ---------------------------------------------------------------------------


class TestExecuteReading:
    def test_lands_immediately_with_current_value(self, conn: sqlite3.Connection):
        goal_id = _measured_goal(conn)
        op = ReadingOperation(goal_id=goal_id, amount=3, occurred_on="2026-08-10")
        result = execute_operations(conn, [op], date(2026, 8, 10))

        assert len(result.receipts) == 1
        assert "3" in result.receipts[0].text
        assert "25%" in result.receipts[0].text  # 3/12


# ---------------------------------------------------------------------------
# The mixed-message test (04's own headline example)
# ---------------------------------------------------------------------------


class TestMixedMessage:
    def test_gym_done_lunch_and_dentist_produces_three_writes(self, conn: sqlite3.Connection):
        habit_id = _habit(conn)
        takeaways_id = _allowance(conn, "Takeaways")
        personal_id = _area_id(conn, "Personal")

        ops = [
            CompletionOperation(habit_id=habit_id, habit_name="Gym", completed_on="2026-08-10"),
            EntryOperation(amount=1200, unit="USD", occurred_on="2026-08-10", allowance_ids=(takeaways_id,)),
            ItemOperation(item_kind="Task", body="call the dentist", area_id=personal_id, due_date="2026-08-14"),
        ]
        result = execute_operations(conn, ops, date(2026, 8, 10))

        assert len(result.receipts) == 3
        assert result.questions == []
        assert result.pending == []
        assert conn.execute("SELECT COUNT(*) AS n FROM habit_completion").fetchone()["n"] == 1
        assert conn.execute("SELECT COUNT(*) AS n FROM entry").fetchone()["n"] == 1
        assert conn.execute(
            "SELECT COUNT(*) AS n FROM item WHERE body = 'call the dentist'"
        ).fetchone()["n"] == 1


# ---------------------------------------------------------------------------
# ActionOperation -- always waits for a confirming tap
# ---------------------------------------------------------------------------


class TestActionOperationsWaitForConfirmation:
    def test_done_on_item_writes_nothing_until_confirmed(self, conn: sqlite3.Connection):
        from core.items import create_item

        item_id = create_item(conn, Kind.TASK, "water the plants", _area_id(conn, "Personal"), source=Source.SCRIPT)
        op = ActionOperation(verb=ActionVerb.DONE, ref=EntityRef(EntityTable.ITEM, item_id))

        result = execute_operations(conn, [op], date(2026, 8, 10))
        assert result.receipts == []
        assert len(result.pending) == 1
        assert get_item_or_raise(conn, item_id)["status"] == Status.OPEN.value

        receipt = confirm_operation(conn, op, date(2026, 8, 10))
        assert get_item_or_raise(conn, item_id)["status"] == Status.DONE.value
        assert "water the plants" in receipt.text or str(item_id) in receipt.text

    def test_declined_confirmation_writes_nothing_at_all(self, conn: sqlite3.Connection):
        from core.items import create_item

        item_id = create_item(conn, Kind.TASK, "water the plants", _area_id(conn, "Personal"), source=Source.SCRIPT)
        op = ActionOperation(verb=ActionVerb.DONE, ref=EntityRef(EntityTable.ITEM, item_id))

        decline_operation(op)
        assert get_item_or_raise(conn, item_id)["status"] == Status.OPEN.value

    def test_void_entry_waits_then_updates_remaining_on_confirm(self, conn: sqlite3.Connection):
        allowance_id = _allowance(conn, "Takeaways")
        entry_id = create_entry(
            conn, 1200, Unit.USD, date(2026, 8, 10), [allowance_id], date(2026, 8, 10), source=Source.SCRIPT
        )
        op = ActionOperation(verb=ActionVerb.VOID, ref=EntityRef(EntityTable.ENTRY, entry_id))

        result = execute_operations(conn, [op], date(2026, 8, 10))
        assert result.receipts == []
        assert remaining(conn, allowance_id, date(2026, 8, 10)) == 5000 - 1200

        receipt = confirm_operation(conn, op, date(2026, 8, 10))
        assert remaining(conn, allowance_id, date(2026, 8, 10)) == 5000
        assert "Takeaways" in receipt.text


class TestPromoteCreatesNothing:
    def test_promote_returns_a_link_and_creates_nothing(self, conn: sqlite3.Connection):
        from core.items import create_item

        item_id = create_item(conn, Kind.IDEA, "start running", _area_id(conn), source=Source.SCRIPT)
        op = ActionOperation(
            verb=ActionVerb.PROMOTE, ref=EntityRef(EntityTable.ITEM, item_id), argument="habit",
        )

        result = execute_operations(conn, [op], date(2026, 8, 10))
        assert len(result.pending) == 1

        receipt = confirm_operation(conn, op, date(2026, 8, 10))
        assert "/create?from=" in receipt.text
        assert f"from={item_id}" in receipt.text
        assert "kind=habit" in receipt.text

        item = get_item_or_raise(conn, item_id)
        assert item["status"] == Status.OPEN.value
        assert item["promoted_to_kind"] is None

        assert conn.execute("SELECT COUNT(*) AS n FROM habit").fetchone()["n"] == 0

    def test_promote_refuses_an_illegal_transition(self, conn: sqlite3.Connection):
        from core.items import create_item

        # Task -> Goal is not one of the four legal Promote transitions
        # (only Idea->Task/Goal/Habit and Task->Habit are) -- a live Task
        # is enough to prove the refusal without needing a Done one.
        item_id = create_item(conn, Kind.TASK, "already a task", _area_id(conn), source=Source.SCRIPT)
        op = ActionOperation(
            verb=ActionVerb.PROMOTE, ref=EntityRef(EntityTable.ITEM, item_id), argument="goal",
        )
        with pytest.raises(ValueError):
            confirm_operation(conn, op, date(2026, 8, 10))


class TestExtendGoal:
    def test_extend_waits_then_moves_target_date_on_confirm(self, conn: sqlite3.Connection):
        goal_id = create_goal(
            conn, _area_id(conn), "Run a marathon", GoalKind.DATED, target_date=date(2026, 12, 1),
        )
        op = ActionOperation(
            verb=ActionVerb.EXTEND, ref=EntityRef(EntityTable.GOAL, goal_id),
            argument="2027-01-01", reason="training slipped",
        )
        result = execute_operations(conn, [op], date(2026, 11, 1))
        assert result.receipts == []

        receipt = confirm_operation(conn, op, date(2026, 11, 1))
        assert "2027-01-01" in receipt.text
        goal = conn.execute("SELECT target_date FROM goal WHERE id = ?", (goal_id,)).fetchone()
        assert goal["target_date"] == "2027-01-01"
