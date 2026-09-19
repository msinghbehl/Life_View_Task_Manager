"""The Goal Reading log and its two folds -- `current_value` and
`progress` -- plus the proof that a Reading is never an Entry
(LVTM-0011, ticket 25).

Every test is shaped (readings, void, kind) -> figure -- the arithmetic
is the whole point of this phase.
"""
from __future__ import annotations

import inspect
import sqlite3
from datetime import date
from fractions import Fraction

import pytest

from core.goal_readings import (
    add_reading,
    current_value,
    list_live_readings,
    progress,
    void_reading,
)
from core.goals import GoalKind, MeasureKind, create_goal
from core.units import Unit
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _measured_goal(
    conn: sqlite3.Connection,
    start: int,
    target: int,
    measure_kind: MeasureKind,
    unit: Unit = Unit.POUNDS,
) -> int:
    return create_goal(
        conn,
        _area_id(conn),
        "Measured Goal",
        GoalKind.DATED,
        target_date=date(2027, 1, 1),
        unit=unit,
        measure_kind=measure_kind,
        start_value=start,
        target_value=target,
    )


def _qualitative_goal(conn: sqlite3.Connection) -> int:
    return create_goal(conn, _area_id(conn), "Qualitative Goal", GoalKind.DATED, target_date=date(2027, 1, 1))


# ---------------------------------------------------------------------------
# The regression this phase exists to fix
# ---------------------------------------------------------------------------


class TestThe1975Regression:
    def test_the_197_5_regression_returns_12_5_percent_not_110_percent(
        self, conn: sqlite3.Connection
    ):
        """The exact case from the phase brief: a `level` Goal from 200
        to 180 lbs with a 197.5 reading returns 12.5%, not the old
        (wrong) formula's 110%. Amounts are POUNDS' scaled integers
        (LVTM-0007, one decimal place -> tenths of a pound): 200.0 lbs is
        2000, 180.0 lbs is 1800, 197.5 lbs is 1975."""
        start = Unit.POUNDS.parse("200")
        target = Unit.POUNDS.parse("180")
        reading = Unit.POUNDS.parse("197.5")
        assert (start, target, reading) == (2000, 1800, 1975)

        goal_id = _measured_goal(conn, start=start, target=target, measure_kind=MeasureKind.LEVEL)
        add_reading(conn, goal_id, reading, date(2026, 9, 1), date(2026, 9, 1), source=Source.SCRIPT)

        result = progress(conn, goal_id)

        assert result == Fraction(1, 8)
        assert result == Fraction(-25, -200)
        wrong_formula_would_have_said = Fraction(reading, target)
        assert result != wrong_formula_would_have_said
        assert wrong_formula_would_have_said > 1  # the bug: 110% "complete"


# ---------------------------------------------------------------------------
# Ascending and descending through one formula
# ---------------------------------------------------------------------------


class TestAscendingAndDescending:
    def test_ascending_savings_goal(self, conn: sqlite3.Connection):
        goal_id = _measured_goal(conn, start=0, target=5000, measure_kind=MeasureKind.SUM, unit=Unit.USD)
        add_reading(conn, goal_id, 2000, date(2026, 9, 1), date(2026, 9, 1), source=Source.SCRIPT)
        assert current_value(conn, goal_id) == 2000
        assert progress(conn, goal_id) == Fraction(2000, 5000) == Fraction(2, 5)

    def test_descending_weight_goal(self, conn: sqlite3.Connection):
        goal_id = _measured_goal(conn, start=2000, target=1800, measure_kind=MeasureKind.LEVEL)
        add_reading(conn, goal_id, 1900, date(2026, 9, 1), date(2026, 9, 1), source=Source.SCRIPT)
        assert current_value(conn, goal_id) == 1900
        # (1900 - 2000) / (1800 - 2000) = -100 / -200 = 1/2
        assert progress(conn, goal_id) == Fraction(1, 2)

    def test_progress_may_exceed_one(self, conn: sqlite3.Connection):
        goal_id = _measured_goal(conn, start=0, target=100, measure_kind=MeasureKind.SUM, unit=Unit.COUNT)
        add_reading(conn, goal_id, 150, date(2026, 9, 1), date(2026, 9, 1), source=Source.SCRIPT)
        assert progress(conn, goal_id) == Fraction(3, 2)

    def test_no_readings_yet_progress_is_zero(self, conn: sqlite3.Connection):
        goal_id = _measured_goal(conn, start=0, target=100, measure_kind=MeasureKind.SUM, unit=Unit.COUNT)
        assert current_value(conn, goal_id) == 0
        assert progress(conn, goal_id) == Fraction(0)


# ---------------------------------------------------------------------------
# sum vs level folds, including voids at the head and middle of the log
# ---------------------------------------------------------------------------


class TestSumFold:
    def test_sum_adds_every_live_reading_to_start_value(self, conn: sqlite3.Connection):
        goal_id = _measured_goal(conn, start=0, target=300, measure_kind=MeasureKind.SUM, unit=Unit.COUNT)
        add_reading(conn, goal_id, 5, date(2026, 9, 1), date(2026, 9, 3), source=Source.SCRIPT)
        add_reading(conn, goal_id, 10, date(2026, 9, 2), date(2026, 9, 3), source=Source.SCRIPT)
        add_reading(conn, goal_id, 15, date(2026, 9, 3), date(2026, 9, 3), source=Source.SCRIPT)
        assert current_value(conn, goal_id) == 30

    def test_voiding_a_middle_reading_changes_the_sum_total(self, conn: sqlite3.Connection):
        goal_id = _measured_goal(conn, start=0, target=300, measure_kind=MeasureKind.SUM, unit=Unit.COUNT)
        add_reading(conn, goal_id, 5, date(2026, 9, 1), date(2026, 9, 3), source=Source.SCRIPT)
        middle_id = add_reading(conn, goal_id, 10, date(2026, 9, 2), date(2026, 9, 3), source=Source.SCRIPT)
        add_reading(conn, goal_id, 15, date(2026, 9, 3), date(2026, 9, 3), source=Source.SCRIPT)
        assert current_value(conn, goal_id) == 30

        void_reading(conn, middle_id)
        assert current_value(conn, goal_id) == 20  # 5 + 15, the middle 10 dropped


class TestLevelFold:
    def test_level_reads_only_the_latest_live_reading(self, conn: sqlite3.Connection):
        goal_id = _measured_goal(conn, start=2000, target=1800, measure_kind=MeasureKind.LEVEL)
        add_reading(conn, goal_id, 2000, date(2026, 9, 1), date(2026, 9, 3), source=Source.SCRIPT)
        add_reading(conn, goal_id, 1990, date(2026, 9, 2), date(2026, 9, 3), source=Source.SCRIPT)
        add_reading(conn, goal_id, 1975, date(2026, 9, 3), date(2026, 9, 3), source=Source.SCRIPT)
        assert current_value(conn, goal_id) == 1975

    def test_voiding_the_latest_reading_falls_back_to_the_previous_live_one(
        self, conn: sqlite3.Connection
    ):
        """Validation gate: voiding the LATEST reading on a `level` Goal
        falls back to the previous live one."""
        goal_id = _measured_goal(conn, start=2000, target=1800, measure_kind=MeasureKind.LEVEL)
        add_reading(conn, goal_id, 2000, date(2026, 9, 1), date(2026, 9, 3), source=Source.SCRIPT)
        middle_id = add_reading(conn, goal_id, 1990, date(2026, 9, 2), date(2026, 9, 3), source=Source.SCRIPT)
        latest_id = add_reading(conn, goal_id, 1975, date(2026, 9, 3), date(2026, 9, 3), source=Source.SCRIPT)
        assert current_value(conn, goal_id) == 1975

        void_reading(conn, latest_id)
        assert current_value(conn, goal_id) == 1990  # falls back to the previous live one

        void_reading(conn, middle_id)
        assert current_value(conn, goal_id) == 2000  # falls back again, to the first

    def test_voiding_a_middle_reading_changes_nothing_for_level(self, conn: sqlite3.Connection):
        """Validation gate: voiding a MIDDLE reading on a `level` Goal
        changes NOTHING -- only the latest live reading matters."""
        goal_id = _measured_goal(conn, start=2000, target=1800, measure_kind=MeasureKind.LEVEL)
        add_reading(conn, goal_id, 2000, date(2026, 9, 1), date(2026, 9, 3), source=Source.SCRIPT)
        middle_id = add_reading(conn, goal_id, 1990, date(2026, 9, 2), date(2026, 9, 3), source=Source.SCRIPT)
        add_reading(conn, goal_id, 1975, date(2026, 9, 3), date(2026, 9, 3), source=Source.SCRIPT)
        assert current_value(conn, goal_id) == 1975

        void_reading(conn, middle_id)
        assert current_value(conn, goal_id) == 1975  # unchanged


# ---------------------------------------------------------------------------
# Guardrails
# ---------------------------------------------------------------------------


class TestReadingGuardrails:
    def test_cannot_log_a_reading_against_an_unmeasured_goal(self, conn: sqlite3.Connection):
        goal_id = _qualitative_goal(conn)
        with pytest.raises(ValueError, match="not measured"):
            add_reading(conn, goal_id, 10, date(2026, 9, 1), date(2026, 9, 1), source=Source.SCRIPT)

    def test_current_value_raises_for_an_unmeasured_goal(self, conn: sqlite3.Connection):
        goal_id = _qualitative_goal(conn)
        with pytest.raises(ValueError, match="not measured"):
            current_value(conn, goal_id)

    def test_progress_raises_for_an_unmeasured_goal(self, conn: sqlite3.Connection):
        goal_id = _qualitative_goal(conn)
        with pytest.raises(ValueError, match="not measured"):
            progress(conn, goal_id)

    def test_cannot_log_a_reading_for_a_future_date(self, conn: sqlite3.Connection):
        goal_id = _measured_goal(conn, start=0, target=100, measure_kind=MeasureKind.SUM, unit=Unit.COUNT)
        with pytest.raises(ValueError, match="future"):
            add_reading(conn, goal_id, 5, date(2026, 9, 5), date(2026, 9, 1), source=Source.SCRIPT)

    def test_amount_must_be_int(self, conn: sqlite3.Connection):
        goal_id = _measured_goal(conn, start=0, target=100, measure_kind=MeasureKind.SUM, unit=Unit.COUNT)
        with pytest.raises(TypeError):
            add_reading(conn, goal_id, 5.5, date(2026, 9, 1), date(2026, 9, 1), source=Source.SCRIPT)  # type: ignore[arg-type]

    def test_void_a_nonexistent_reading_raises(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError, match="no live reading"):
            void_reading(conn, 999)

    def test_list_live_readings_excludes_voided(self, conn: sqlite3.Connection):
        goal_id = _measured_goal(conn, start=0, target=100, measure_kind=MeasureKind.SUM, unit=Unit.COUNT)
        first_id = add_reading(conn, goal_id, 5, date(2026, 9, 1), date(2026, 9, 2), source=Source.SCRIPT)
        add_reading(conn, goal_id, 10, date(2026, 9, 2), date(2026, 9, 2), source=Source.SCRIPT)
        void_reading(conn, first_id)
        live = list_live_readings(conn, goal_id)
        assert [r["amount"] for r in live] == [10]


# ---------------------------------------------------------------------------
# A Reading is never an Entry (LVTM-0011)
# ---------------------------------------------------------------------------


class TestReadingIsNotAnEntry:
    def test_logging_a_reading_writes_no_entry_row(self, conn: sqlite3.Connection):
        goal_id = _measured_goal(conn, start=0, target=100, measure_kind=MeasureKind.SUM, unit=Unit.COUNT)
        before = conn.execute("SELECT COUNT(*) AS n FROM entry").fetchone()["n"]
        add_reading(conn, goal_id, 10, date(2026, 9, 1), date(2026, 9, 1), source=Source.SCRIPT)
        after = conn.execute("SELECT COUNT(*) AS n FROM entry").fetchone()["n"]
        assert before == after == 0

    def test_a_reading_never_moves_an_unrelated_allowances_remaining(
        self, conn: sqlite3.Connection
    ):
        from core.allowance_log import remaining
        from core.allowances import AllowancePeriod, Direction, create_allowance

        allowance_id = create_allowance(
            conn,
            _area_id(conn),
            "Calories",
            Direction.CAP,
            AllowancePeriod.DAY,
            Unit.CALORIES,
            2000,
            date(2026, 9, 1),
        )
        before = remaining(conn, allowance_id, date(2026, 9, 1))

        goal_id = _measured_goal(conn, start=0, target=5000, measure_kind=MeasureKind.SUM, unit=Unit.USD)
        add_reading(conn, goal_id, 500, date(2026, 9, 1), date(2026, 9, 1), source=Source.SCRIPT)

        after = remaining(conn, allowance_id, date(2026, 9, 1))
        assert before == after == 2000

    @pytest.mark.parametrize(
        "module_name",
        [
            "core.goals",
            "core.goal_readings",
            "core.goal_progress",
            "core.goal_extensions",
            "core.goal_reviews",
        ],
    )
    def test_no_new_goal_module_touches_the_entry_table(self, module_name: str):
        """An AST-level cross-check: no `conn.execute`/`executescript` SQL
        string literal in any of this phase's modules ever mentions
        `entry` -- the Reading path is fully independent of the Entry
        path (LVTM-0011). Deliberately AST-based, not a raw substring
        search over the whole source: several of these modules'
        docstrings *discuss* Entry by name (to explain the split), which
        a naive text search would wrongly flag."""
        import ast
        import importlib

        module = importlib.import_module(module_name)
        tree = ast.parse(inspect.getsource(module))

        sql_literals: list[str] = []
        for node in ast.walk(tree):
            is_execute_call = (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in ("execute", "executescript")
            )
            if is_execute_call and node.args and isinstance(node.args[0], ast.Constant):
                value = node.args[0].value
                if isinstance(value, str):
                    sql_literals.append(value.lower())

        for sql in sql_literals:
            assert "entry" not in sql, f"{module_name} issues SQL touching `entry`: {sql!r}"

        assert "core.entries" not in inspect.getsource(module)
