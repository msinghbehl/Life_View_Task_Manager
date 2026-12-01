"""Editing a measured Goal must never collapse the progress denominator.

⚠️ Found by adversarial review of ticket 32, not by a user. `edit_goal`
became a SECOND write path to `start_value`/`target_value` while
`core.goal_readings.progress` still carried a comment reasoning that
"create_goal already refuses start_value == target_value, so this
denominator is never zero". One PATCH setting the two equal made
`progress` raise `ZeroDivisionError` on every subsequent read --
uncaught by `api_routes/widgets/goals.py` and
`api_routes/goal_absorption.py`, so the Growth view, the Area page and
the Goal block all 500'd for that Goal, with no way back except another
lucky PATCH.

These tests drive `core` DIRECTLY, bypassing HTTP, because that is the
rule the ticket's own D4 states: a rule enforced only in `api_routes/` is
a rule the bot can bypass.
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.goal_readings import progress
from core.goals import GoalKind, MeasureKind, create_goal
from core.goals_edit import edit_goal
from core.units import Unit

TODAY = date(2026, 9, 5)


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _measured_goal(conn: sqlite3.Connection) -> int:
    return create_goal(
        conn, _area_id(conn), "Lose weight", GoalKind.OPEN_ENDED,
        unit=Unit.POUNDS, measure_kind=MeasureKind.LEVEL,
        start_value=2150, target_value=2000,
    )


class TestTheDenominatorCannotCollapse:
    def test_editing_target_to_equal_the_stored_start_is_refused(self, conn: sqlite3.Connection):
        """The supplied field alone looks fine -- it is only degenerate
        against the value already stored, which is why the check must read
        the row rather than only its arguments."""
        goal_id = _measured_goal(conn)

        with pytest.raises(ValueError, match="must differ"):
            edit_goal(conn, goal_id, target_value=2150, today=TODAY)

        assert progress(conn, goal_id, today=date(2026, 12, 9)) is not None  # still readable

    def test_editing_start_to_equal_the_stored_target_is_refused(self, conn: sqlite3.Connection):
        goal_id = _measured_goal(conn)

        with pytest.raises(ValueError, match="must differ"):
            edit_goal(conn, goal_id, start_value=2000, today=TODAY)

    def test_setting_both_equal_in_one_call_is_refused(self, conn: sqlite3.Connection):
        goal_id = _measured_goal(conn)

        with pytest.raises(ValueError, match="must differ"):
            edit_goal(conn, goal_id, start_value=1800, target_value=1800, today=TODAY)

    def test_a_legitimate_retarget_still_works(self, conn: sqlite3.Connection):
        """The guard must refuse only the degenerate case -- retargeting is
        a plain bucket-4 edit and has to keep working."""
        goal_id = _measured_goal(conn)

        edit_goal(conn, goal_id, target_value=1900, today=TODAY)

        row = conn.execute("SELECT target_value FROM goal WHERE id = ?", (goal_id,)).fetchone()
        assert row["target_value"] == 1900
        assert progress(conn, goal_id, today=date(2026, 12, 9)) is not None

    def test_the_refused_edit_left_the_row_untouched(self, conn: sqlite3.Connection):
        goal_id = _measured_goal(conn)

        with pytest.raises(ValueError):
            edit_goal(conn, goal_id, target_value=2150, today=TODAY)

        row = conn.execute(
            "SELECT start_value, target_value FROM goal WHERE id = ?", (goal_id,)
        ).fetchone()
        assert (row["start_value"], row["target_value"]) == (2150, 2000)


class TestMeasureFieldsStayAllOrNothing:
    def test_setting_a_measure_value_on_an_unmeasured_goal_is_refused(
        self, conn: sqlite3.Connection
    ):
        """The four measured fields are all-or-nothing (ticket 25). Setting
        one of them on a Goal that has no measure left `start_value=5,
        target_value=NULL`, which `progress` cannot read at all."""
        goal_id = create_goal(conn, _area_id(conn), "Ship it", GoalKind.OPEN_ENDED)

        with pytest.raises(ValueError, match="no measure"):
            edit_goal(conn, goal_id, start_value=5, today=TODAY)

        row = conn.execute("SELECT start_value FROM goal WHERE id = ?", (goal_id,)).fetchone()
        assert row["start_value"] is None
