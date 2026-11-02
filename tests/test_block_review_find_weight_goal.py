"""`core.training.block_review.find_weight_goal_id` -- the "named weight Goal"
resolver (ticket 113) shared by `api_routes/training_block_review.py`
and `notifier_ops/nightly.py`, split into its own tiny test file since
it is a small, standalone addition to an otherwise-shipped module.
"""
from __future__ import annotations

import sqlite3

from core.training.block_review import find_weight_goal_id
from core.goals import GoalKind, MeasureKind, create_goal
from core.units import Unit


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


class TestFindWeightGoalId:
    def test_none_when_no_weight_goal_exists(self, conn: sqlite3.Connection):
        assert find_weight_goal_id(conn) is None

    def test_finds_the_live_goal_measured_in_pounds(self, conn: sqlite3.Connection):
        """Mutant: filter on `unit = 'CALORIES'` instead of `'POUNDS'` --
        this Goal would no longer be found, failing the `== goal_id`
        assertion with `None`."""
        goal_id = create_goal(
            conn, _area_id(conn), "Reach target weight", GoalKind.OPEN_ENDED,
            unit=Unit.POUNDS, measure_kind=MeasureKind.LEVEL, start_value=2150, target_value=2000,
        )
        assert find_weight_goal_id(conn) == goal_id

    def test_ignores_a_soft_deleted_weight_goal(self, conn: sqlite3.Connection):
        """Mutant: query `FROM goal` instead of `goal_live` -- a deleted
        Goal would still be found, failing the `is None` assertion."""
        from core.goals import delete_goal

        goal_id = create_goal(
            conn, _area_id(conn), "Reach target weight", GoalKind.OPEN_ENDED,
            unit=Unit.POUNDS, measure_kind=MeasureKind.LEVEL, start_value=2150, target_value=2000,
        )
        delete_goal(conn, goal_id)
        assert find_weight_goal_id(conn) is None

    def test_other_units_do_not_count_as_the_weight_goal(self, conn: sqlite3.Connection):
        create_goal(
            conn, _area_id(conn), "Save $500", GoalKind.OPEN_ENDED,
            unit=Unit.USD, measure_kind=MeasureKind.LEVEL, start_value=0, target_value=50000,
        )
        assert find_weight_goal_id(conn) is None
