"""Goal entity: create/delete, the measured-field all-or-nothing rule,
and the explicit-only lifecycle (mark_achieved/mark_missed) (ticket 25).
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.goals import (
    GoalKind,
    GoalStatus,
    MeasureKind,
    create_goal,
    delete_goal,
    get_goal,
    goal_status,
    mark_achieved,
    mark_missed,
)
from core.units import Unit
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _dated_goal(conn: sqlite3.Connection, target_date: date = date(2027, 1, 1)) -> int:
    return create_goal(conn, _area_id(conn), "Run a marathon", GoalKind.DATED, target_date=target_date)


def _open_ended_goal(conn: sqlite3.Connection) -> int:
    return create_goal(conn, _area_id(conn), "Read more", GoalKind.OPEN_ENDED)


def _measured_dated_goal(
    conn: sqlite3.Connection,
    start: int = 200,
    target: int = 180,
    unit: Unit = Unit.POUNDS,
    measure_kind: MeasureKind = MeasureKind.LEVEL,
    target_date: date = date(2027, 1, 1),
) -> int:
    return create_goal(
        conn,
        _area_id(conn),
        "Lose weight",
        GoalKind.DATED,
        target_date=target_date,
        unit=unit,
        measure_kind=measure_kind,
        start_value=start,
        target_value=target,
    )


# ---------------------------------------------------------------------------
# create_goal
# ---------------------------------------------------------------------------


class TestCreateGoal:
    def test_creates_a_dated_goal(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn, date(2027, 6, 1))
        row = get_goal(conn, goal_id)
        assert row["kind"] == "dated"
        assert row["target_date"] == "2027-06-01"
        assert row["review_cadence_days"] is None
        assert row["deleted_at"] is None
        assert row["achieved_at"] is None
        assert row["missed_at"] is None

    def test_dated_goal_requires_a_target_date(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError, match="target_date"):
            create_goal(conn, _area_id(conn), "No date", GoalKind.DATED)

    def test_dated_goal_rejects_a_review_cadence(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError, match="review_cadence_days"):
            create_goal(
                conn,
                _area_id(conn),
                "Bad",
                GoalKind.DATED,
                target_date=date(2027, 1, 1),
                review_cadence_days=30,
            )

    def test_creates_an_open_ended_goal_with_default_cadence(self, conn: sqlite3.Connection):
        goal_id = _open_ended_goal(conn)
        row = get_goal(conn, goal_id)
        assert row["kind"] == "open_ended"
        assert row["target_date"] is None
        assert row["review_cadence_days"] == 30

    def test_open_ended_goal_accepts_a_custom_cadence(self, conn: sqlite3.Connection):
        goal_id = create_goal(conn, _area_id(conn), "Read more", GoalKind.OPEN_ENDED, review_cadence_days=14)
        row = get_goal(conn, goal_id)
        assert row["review_cadence_days"] == 14

    def test_open_ended_goal_rejects_a_target_date(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError, match="target_date"):
            create_goal(
                conn, _area_id(conn), "Bad", GoalKind.OPEN_ENDED, target_date=date(2027, 1, 1)
            )

    def test_name_must_not_be_empty(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError, match="empty"):
            create_goal(conn, _area_id(conn), "   ", GoalKind.DATED, target_date=date(2027, 1, 1))

    def test_rejects_unsorted_area(self, conn: sqlite3.Connection):
        unsorted_id = conn.execute("SELECT id FROM area WHERE is_unsorted = 1").fetchone()["id"]
        with pytest.raises(ValueError):
            create_goal(conn, unsorted_id, "Bad", GoalKind.DATED, target_date=date(2027, 1, 1))

    def test_creates_a_measured_goal(self, conn: sqlite3.Connection):
        goal_id = _measured_dated_goal(conn)
        row = get_goal(conn, goal_id)
        assert row["unit"] == "POUNDS"
        assert row["measure_kind"] == "level"
        assert row["start_value"] == 200
        assert row["target_value"] == 180

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"unit": Unit.POUNDS},
            {"measure_kind": MeasureKind.LEVEL},
            {"start_value": 200},
            {"target_value": 180},
            {"unit": Unit.POUNDS, "measure_kind": MeasureKind.LEVEL},
            {"unit": Unit.POUNDS, "start_value": 200, "target_value": 180},
        ],
    )
    def test_measured_fields_are_all_or_nothing(self, conn: sqlite3.Connection, kwargs: dict):
        with pytest.raises(ValueError, match="together, or not at all"):
            create_goal(
                conn, _area_id(conn), "Bad", GoalKind.DATED, target_date=date(2027, 1, 1), **kwargs
            )

    def test_start_and_target_must_differ(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError, match="differ"):
            create_goal(
                conn,
                _area_id(conn),
                "Bad",
                GoalKind.DATED,
                target_date=date(2027, 1, 1),
                unit=Unit.POUNDS,
                measure_kind=MeasureKind.LEVEL,
                start_value=180,
                target_value=180,
            )

    def test_qualitative_goal_has_no_measure_fields(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn)
        row = get_goal(conn, goal_id)
        assert row["unit"] is None
        assert row["measure_kind"] is None
        assert row["start_value"] is None
        assert row["target_value"] is None


# ---------------------------------------------------------------------------
# delete_goal
# ---------------------------------------------------------------------------


class TestDeleteGoal:
    def test_soft_deletes(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn)
        delete_goal(conn, goal_id)
        row = get_goal(conn, goal_id)
        assert row["deleted_at"] is not None

    def test_double_delete_raises(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn)
        delete_goal(conn, goal_id)
        with pytest.raises(ValueError, match="already deleted"):
            delete_goal(conn, goal_id)


# ---------------------------------------------------------------------------
# goal_status / mark_achieved / mark_missed -- explicit-only
# ---------------------------------------------------------------------------


class TestLifecycle:
    def test_new_goal_is_active(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn)
        assert goal_status(conn, goal_id) is GoalStatus.ACTIVE

    def test_mark_achieved(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn)
        mark_achieved(conn, goal_id, date(2026, 9, 1))
        assert goal_status(conn, goal_id) is GoalStatus.ACHIEVED
        row = get_goal(conn, goal_id)
        assert row["achieved_at"] == "2026-09-01"

    def test_mark_missed(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn)
        mark_missed(conn, goal_id, date(2026, 9, 1))
        assert goal_status(conn, goal_id) is GoalStatus.MISSED

    def test_cannot_mark_achieved_twice(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn)
        mark_achieved(conn, goal_id, date(2026, 9, 1))
        with pytest.raises(ValueError, match="already marked Achieved"):
            mark_achieved(conn, goal_id, date(2026, 9, 2))

    def test_cannot_mark_missed_after_achieved(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn)
        mark_achieved(conn, goal_id, date(2026, 9, 1))
        with pytest.raises(ValueError, match="already marked Achieved"):
            mark_missed(conn, goal_id, date(2026, 9, 2))

    def test_cannot_mark_achieved_after_missed(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn)
        mark_missed(conn, goal_id, date(2026, 9, 1))
        with pytest.raises(ValueError, match="already marked Missed"):
            mark_achieved(conn, goal_id, date(2026, 9, 2))

    def test_reaching_target_does_not_auto_achieve(self, conn: sqlite3.Connection):
        """LVTM-0011: "nothing auto-closes on reaching the target" --
        crossing 100% (or overshooting it) never itself flips
        achieved_at. Exercised at the fold seam via `core.goal_readings`."""
        from core.goal_readings import add_reading, progress

        goal_id = _measured_dated_goal(conn, start=0, target=100, measure_kind=MeasureKind.SUM, unit=Unit.COUNT)
        add_reading(conn, goal_id, 150, date(2026, 9, 1), date(2026, 9, 1), source=Source.SCRIPT)
        assert progress(conn, goal_id, today=date(2026, 12, 9)) > 1
        assert goal_status(conn, goal_id) is GoalStatus.ACTIVE
        row = get_goal(conn, goal_id)
        assert row["achieved_at"] is None
