"""The bot may create a commitment, but only behind a confirmation gate
([LVTM-0029](../docs/adr/0029-the-bot-may-create-a-commitment-behind-a-confirmation-gate.md),
amending LVTM-0009).

The gate is the whole feature, so most of this file is about what does
*not* happen: nothing is written until a ✅ tap, the prompt must name
every permanent field before that tap can mean anything, and an off-list
value never reaches storage.
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from bot_ops.classifier_parse import parse_response
from bot_ops.classifier_prompt import ClassifierContext
from bot_ops.execute import confirm_operation, decline_operation, execute_operations
from bot_ops.operations import CommitmentKind, CreateOperation
from core.allowances import AllowancePeriod, Direction
from core.habits import ScheduleKind, schedule_versions_for

TODAY = date(2026, 9, 5)


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _context(conn: sqlite3.Connection) -> ClassifierContext:
    areas = [r for r in conn.execute("SELECT * FROM area_live WHERE is_unsorted = 0").fetchall()]
    return ClassifierContext(areas=areas, habits=[], allowances=[], measured_goals=[])


def _habit_op(area_id: int) -> CreateOperation:
    return CreateOperation(
        commitment_kind=CommitmentKind.HABIT,
        name="Gym",
        area_id=area_id,
        schedule_kind=ScheduleKind.N_PER_WEEK.value,
        n_per_week=3,
    )


class TestTheGateHolds:
    def test_a_create_never_writes_inline_only_pends(self, conn: sqlite3.Connection):
        """⚠️ The core of LVTM-0029 rule 1. `execute_operations` runs the
        model's output; if a creation could land here, the confirmation
        gate would be decorative."""
        area_id = _area_id(conn, "Fitness")
        result = execute_operations(conn, [_habit_op(area_id)], TODAY)

        assert conn.execute("SELECT COUNT(*) AS n FROM habit").fetchone()["n"] == 0
        assert result.receipts == []
        assert len(result.pending) == 1

    def test_confirming_is_what_creates_it(self, conn: sqlite3.Connection):
        area_id = _area_id(conn, "Fitness")
        op = _habit_op(area_id)
        execute_operations(conn, [op], TODAY)

        receipt = confirm_operation(conn, op, TODAY)

        row = conn.execute("SELECT * FROM habit WHERE name = 'Gym'").fetchone()
        assert row is not None
        assert row["area_id"] == area_id
        version = schedule_versions_for(conn, row["id"])[0]
        assert version["n_per_week"] == 3
        assert "Gym" in receipt.text

    def test_declining_leaves_nothing_behind(self, conn: sqlite3.Connection):
        area_id = _area_id(conn, "Fitness")
        op = _habit_op(area_id)
        execute_operations(conn, [op], TODAY)

        message = decline_operation(op)

        assert conn.execute("SELECT COUNT(*) AS n FROM habit").fetchone()["n"] == 0
        assert "Gym" in message


class TestThePromptNamesWhatIsPermanent:
    """⚠️ The ✅ tap stands in for `CreateEntityForm`'s "I understand these
    are permanent" checkbox. That substitution only holds if the prompt
    says what is about to become unchangeable -- a bare "Create Habit
    'Gym'?" would be a rubber stamp on the model's guess."""

    def test_a_habit_prompt_states_its_schedule_and_that_it_is_permanent(
        self, conn: sqlite3.Connection
    ):
        area_id = _area_id(conn, "Fitness")
        pending = execute_operations(conn, [_habit_op(area_id)], TODAY).pending[0]

        assert "Gym" in pending.prompt_text
        assert "Fitness" in pending.prompt_text
        assert "3× per week" in pending.prompt_text
        assert "permanent" in pending.prompt_text.lower()
        assert "can't be changed later" in pending.prompt_text

    def test_a_weekday_habit_prompt_names_the_actual_days(self, conn: sqlite3.Connection):
        area_id = _area_id(conn, "Fitness")
        op = CreateOperation(
            commitment_kind=CommitmentKind.HABIT,
            name="Gym",
            area_id=area_id,
            schedule_kind=ScheduleKind.WEEKDAY_SET.value,
            weekdays=(0, 2, 4),
        )
        pending = execute_operations(conn, [op], TODAY).pending[0]
        assert "Mon Wed Fri" in pending.prompt_text

    def test_an_allowance_prompt_states_direction_period_and_bound(
        self, conn: sqlite3.Connection
    ):
        area_id = _area_id(conn, "Financial")
        op = CreateOperation(
            commitment_kind=CommitmentKind.ALLOWANCE,
            name="Takeout",
            area_id=area_id,
            direction=Direction.CAP.value,
            period=AllowancePeriod.WEEK.value,
            amount=5000,
            unit="USD",
        )
        pending = execute_operations(conn, [op], TODAY).pending[0]

        assert "Cap" in pending.prompt_text
        assert "per week" in pending.prompt_text
        # Scaled back for a human, and the unit named -- "50.00" alone
        # would not say 50 *what*.
        assert "50.00 USD" in pending.prompt_text
        assert "permanent" in pending.prompt_text.lower()


class TestParsingRefusesRatherThanGuesses:
    def test_a_per_day_cadence_is_refused_as_a_habit(self, conn: sqlite3.Connection):
        """⚠️ LVTM-0029 rule 5. "3 times a day" has no Habit representation,
        and the tempting wrong move -- 21 per week -- produces a PERMANENT,
        unfixable schedule. Refusing costs an Unclassified round-trip;
        accepting costs an archive-and-recreate."""
        area_id = _area_id(conn, "Fitness")
        raw = (
            '{"operations": [{"type": "create", "commitment_kind": "habit",'
            f' "name": "Eat fruit", "area_id": {area_id},'
            ' "schedule_kind": "n_per_week", "n_per_week": 21}]}'
        )
        with pytest.raises(ValueError, match="Allowance"):
            parse_response(_context(conn), raw)

    def test_the_same_intent_parses_cleanly_as_an_allowance_floor(
        self, conn: sqlite3.Connection
    ):
        area_id = _area_id(conn, "Fitness")
        raw = (
            '{"operations": [{"type": "create", "commitment_kind": "allowance",'
            f' "name": "Eat fruit", "area_id": {area_id}, "direction": "floor",'
            ' "period": "day", "amount": "3", "unit": "COUNT"}]}'
        )
        (op,) = parse_response(_context(conn), raw)
        assert op.commitment_kind is CommitmentKind.ALLOWANCE
        assert op.direction == "floor"
        assert op.period == "day"
        assert op.amount == 3

    def test_a_commitment_without_an_area_is_refused_not_defaulted_to_unsorted(
        self, conn: sqlite3.Connection
    ):
        """An unplaced capture falls back to Unsorted; an unplaced
        commitment must not (LVTM-0029 rule 4) -- a Habit parked in the
        triage queue would be a permanent resident of it."""
        raw = (
            '{"operations": [{"type": "create", "commitment_kind": "habit",'
            ' "name": "Gym", "area_id": null,'
            ' "schedule_kind": "n_per_week", "n_per_week": 3}]}'
        )
        with pytest.raises(ValueError, match="Area"):
            parse_response(_context(conn), raw)

    def test_an_off_enum_direction_never_reaches_storage(self, conn: sqlite3.Connection):
        area_id = _area_id(conn, "Financial")
        raw = (
            '{"operations": [{"type": "create", "commitment_kind": "allowance",'
            f' "name": "Takeout", "area_id": {area_id}, "direction": "ceiling",'
            ' "period": "week", "amount": "50.00", "unit": "USD"}]}'
        )
        with pytest.raises(ValueError):
            parse_response(_context(conn), raw)
        assert conn.execute("SELECT COUNT(*) AS n FROM allowance").fetchone()["n"] == 0

    def test_an_unknown_area_id_is_refused(self, conn: sqlite3.Connection):
        raw = (
            '{"operations": [{"type": "create", "commitment_kind": "goal",'
            ' "name": "Get promoted", "area_id": 999999}]}'
        )
        with pytest.raises(ValueError, match="not a live"):
            parse_response(_context(conn), raw)


class TestGoalCreation:
    def test_a_goal_from_chat_is_open_ended_and_unmeasured(self, conn: sqlite3.Connection):
        """Matches what `CreateEntityForm` itself creates, so the two
        surfaces agree rather than the bot inventing a target date."""
        area_id = _area_id(conn, "Career")
        op = CreateOperation(
            commitment_kind=CommitmentKind.GOAL, name="Get promoted", area_id=area_id
        )
        execute_operations(conn, [op], TODAY)
        confirm_operation(conn, op, TODAY)

        row = conn.execute("SELECT * FROM goal WHERE name = 'Get promoted'").fetchone()
        assert row["kind"] == "open_ended"
        assert row["target_date"] is None
        assert row["unit"] is None
