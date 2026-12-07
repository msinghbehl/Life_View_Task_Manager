"""Goal links, the progress ladder, and `pace` (ticket 25; LVTM-0011,
LVTM-0019)."""
from __future__ import annotations

import sqlite3
from datetime import date
from fractions import Fraction

import pytest

from core.allowances import AllowancePeriod, Direction, create_allowance
from core.entries import create_entry
from core.goal_progress import (
    GoalProgress,
    LinkedKind,
    ProgressRung,
    link_to_goal,
    linked_entity_ids,
    pace,
    progress_ladder,
    unlink_from_goal,
)
from core.goal_readings import add_reading
from core.goals import GoalKind, MeasureKind, create_goal
from core.habits import ScheduleKind, create_habit
from core.items import Kind, complete_task, create_item
from core.units import Unit
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _dated_goal(conn: sqlite3.Connection, target_date: date = date(2027, 1, 1)) -> int:
    return create_goal(conn, _area_id(conn), "Some Goal", GoalKind.DATED, target_date=target_date)


def _measured_goal(
    conn: sqlite3.Connection, start: int = 2000, target: int = 1800, target_date: date = date(2027, 1, 1)
) -> int:
    return create_goal(
        conn,
        _area_id(conn),
        "Lose weight",
        GoalKind.DATED,
        target_date=target_date,
        unit=Unit.POUNDS,
        measure_kind=MeasureKind.LEVEL,
        start_value=start,
        target_value=target,
    )


def _task(conn: sqlite3.Connection, body: str = "Negotiate a raise") -> int:
    return create_item(conn, Kind.TASK, body, _area_id(conn), source=Source.SCRIPT)


def _habit(conn: sqlite3.Connection) -> int:
    return create_habit(conn, _area_id(conn), "Log weight daily", ScheduleKind.WEEKDAY_SET, date(2026, 8, 3), weekdays={0, 1, 2, 3, 4, 5, 6})


def _allowance(conn: sqlite3.Connection) -> int:
    return create_allowance(
        conn, _area_id(conn), "Calories", Direction.CAP, AllowancePeriod.DAY, Unit.CALORIES, 2000, date(2026, 8, 3)
    )


# ---------------------------------------------------------------------------
# Links
# ---------------------------------------------------------------------------


class TestLinks:
    def test_link_and_list(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn)
        task_id = _task(conn)
        link_to_goal(conn, goal_id, LinkedKind.TASK, task_id)
        assert linked_entity_ids(conn, goal_id, LinkedKind.TASK) == [task_id]

    def test_linking_twice_raises(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn)
        task_id = _task(conn)
        link_to_goal(conn, goal_id, LinkedKind.TASK, task_id)
        with pytest.raises(ValueError, match="already linked"):
            link_to_goal(conn, goal_id, LinkedKind.TASK, task_id)

    def test_unlink(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn)
        task_id = _task(conn)
        link_to_goal(conn, goal_id, LinkedKind.TASK, task_id)
        unlink_from_goal(conn, goal_id, LinkedKind.TASK, task_id)
        assert linked_entity_ids(conn, goal_id, LinkedKind.TASK) == []

    def test_unlinking_a_nonexistent_link_raises(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn)
        with pytest.raises(ValueError, match="not linked"):
            unlink_from_goal(conn, goal_id, LinkedKind.TASK, 999)

    def test_a_task_can_link_to_two_goals(self, conn: sqlite3.Connection):
        """Validation gate: a Task linked to two different Goals moves
        both Goals' Task-share percentage when completed."""
        task_id = _task(conn)
        goal_a = _dated_goal(conn)
        goal_b = _dated_goal(conn)
        link_to_goal(conn, goal_a, LinkedKind.TASK, task_id)
        link_to_goal(conn, goal_b, LinkedKind.TASK, task_id)

        assert progress_ladder(conn, goal_a, today=date(2026, 12, 9)) == GoalProgress(ProgressRung.TASK_SHARE, Fraction(0, 1))
        assert progress_ladder(conn, goal_b, today=date(2026, 12, 9)) == GoalProgress(ProgressRung.TASK_SHARE, Fraction(0, 1))

        complete_task(conn, task_id)

        assert progress_ladder(conn, goal_a, today=date(2026, 12, 9)) == GoalProgress(ProgressRung.TASK_SHARE, Fraction(1, 1))
        assert progress_ladder(conn, goal_b, today=date(2026, 12, 9)) == GoalProgress(ProgressRung.TASK_SHARE, Fraction(1, 1))


# ---------------------------------------------------------------------------
# The progress ladder -- measure > task-share > plain, top-down
# ---------------------------------------------------------------------------


class TestProgressLadder:
    def test_measured_goal_resolves_to_the_measure_rung(self, conn: sqlite3.Connection):
        goal_id = _measured_goal(conn)
        add_reading(conn, goal_id, 1900, date(2026, 9, 1), date(2026, 9, 1), source=Source.SCRIPT)
        result = progress_ladder(conn, goal_id, today=date(2026, 12, 9))
        assert result.rung is ProgressRung.MEASURE
        assert result.fraction == Fraction(1, 2)

    def test_measured_goal_ignores_linked_tasks_entirely(self, conn: sqlite3.Connection):
        """A measured Goal never falls through to Task-share, and a
        linked Task's completion status has zero effect on its
        percentage."""
        goal_id = _measured_goal(conn)
        add_reading(conn, goal_id, 1900, date(2026, 9, 1), date(2026, 9, 1), source=Source.SCRIPT)
        task_id = _task(conn)
        link_to_goal(conn, goal_id, LinkedKind.TASK, task_id)

        before = progress_ladder(conn, goal_id, today=date(2026, 12, 9))
        complete_task(conn, task_id)
        after = progress_ladder(conn, goal_id, today=date(2026, 12, 9))

        assert before == after == GoalProgress(ProgressRung.MEASURE, Fraction(1, 2))

    def test_unmeasured_goal_with_linked_tasks_falls_to_task_share(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn)
        done_task = _task(conn, "Task A")
        open_task = _task(conn, "Task B")
        link_to_goal(conn, goal_id, LinkedKind.TASK, done_task)
        link_to_goal(conn, goal_id, LinkedKind.TASK, open_task)
        complete_task(conn, done_task)

        result = progress_ladder(conn, goal_id, today=date(2026, 12, 9))
        assert result.rung is ProgressRung.TASK_SHARE
        assert result.fraction == Fraction(1, 2)

    def test_unmeasured_goal_with_no_links_is_plain(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn)
        result = progress_ladder(conn, goal_id, today=date(2026, 12, 9))
        assert result == GoalProgress(ProgressRung.PLAIN, None)

    def test_linked_habits_and_allowances_never_move_the_percentage(
        self, conn: sqlite3.Connection
    ):
        """Validation gate: a Goal with linked Habits and Allowances and
        no measure does NOT have their period-outcome adherence counted
        at either rung -- confirmed here by driving both to genuinely
        different outcomes (a met Habit day and a breached Allowance
        day) and showing the ladder is unmoved, still PLAIN."""
        from core.allowance_log import current_streak as allowance_streak
        from core.habit_log import current_streak as habit_streak
        from core.habit_log import log_completion

        goal_id = _dated_goal(conn)
        habit_id = _habit(conn)
        allowance_id = _allowance(conn)
        link_to_goal(conn, goal_id, LinkedKind.HABIT, habit_id)
        link_to_goal(conn, goal_id, LinkedKind.ALLOWANCE, allowance_id)

        before = progress_ladder(conn, goal_id, today=date(2026, 12, 9))
        assert before == GoalProgress(ProgressRung.PLAIN, None)

        # Drive the Habit to a real streak and breach the Allowance --
        # both now have non-trivial, very different period-outcome
        # states, and the Goal's ladder result must not move at all.
        log_completion(conn, habit_id, date(2026, 8, 3), date(2026, 8, 4), source=Source.SCRIPT)
        create_entry(conn, 5000, Unit.CALORIES, date(2026, 8, 3), [allowance_id], date(2026, 8, 4), source=Source.SCRIPT)

        assert habit_streak(conn, habit_id, date(2026, 8, 4)) >= 0  # sanity: fold runs
        assert allowance_streak(conn, allowance_id, date(2026, 8, 4)) >= 0  # sanity: fold runs

        after = progress_ladder(conn, goal_id, today=date(2026, 12, 9))
        assert after == before == GoalProgress(ProgressRung.PLAIN, None)


# ---------------------------------------------------------------------------
# Pace -- Dated + Measured only, steepens as you fall behind
# ---------------------------------------------------------------------------


class TestPace:
    def test_pace_is_none_for_open_ended_goals(self, conn: sqlite3.Connection):
        goal_id = create_goal(
            conn,
            _area_id(conn),
            "Read more",
            GoalKind.OPEN_ENDED,
            unit=Unit.COUNT,
            measure_kind=MeasureKind.SUM,
            start_value=0,
            target_value=300,
        )
        assert pace(conn, goal_id, date(2026, 9, 1)) is None

    def test_pace_is_none_for_an_unmeasured_dated_goal(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn)
        assert pace(conn, goal_id, date(2026, 9, 1)) is None

    def _ascending_goal(self, conn: sqlite3.Connection, target_date: date) -> int:
        """An ascending (savings-shaped) Measured Goal, `start=0`,
        `target=700`, no Readings yet (`current=0`) -- kept ascending so
        `pace`'s sign is unambiguous while asserting "steepens" (a
        descending Goal's `pace` is legitimately negative, per the one
        formula's sign falling out of direction exactly like `progress`;
        that sign convention is exercised separately below)."""
        return create_goal(
            conn,
            _area_id(conn),
            "Save 700",
            GoalKind.DATED,
            target_date=target_date,
            unit=Unit.COUNT,
            measure_kind=MeasureKind.SUM,
            start_value=0,
            target_value=700,
        )

    def test_pace_computes_remaining_per_week(self, conn: sqlite3.Connection):
        # 700 to go, 70 days (10 weeks) left -> 70/week.
        goal_id = self._ascending_goal(conn, target_date=date(2026, 11, 10))
        result = pace(conn, goal_id, date(2026, 9, 1))
        assert result == Fraction(70)

    def test_pace_steepens_as_you_fall_behind(self, conn: sqlite3.Connection):
        """The same remaining amount, closer to the deadline, must
        demand a steeper weekly pace -- proving it is recomputed fresh
        rather than fixed at creation (LVTM-0011)."""
        goal_id = self._ascending_goal(conn, target_date=date(2026, 11, 10))

        early_pace = pace(conn, goal_id, date(2026, 9, 1))  # ~70 days left
        late_pace = pace(conn, goal_id, date(2026, 10, 31))  # ~10 days left, same 700 left

        assert early_pace is not None and late_pace is not None
        assert late_pace > early_pace  # 70/week early -> 490/week late

    def test_pace_sign_falls_out_of_direction_like_progress(self, conn: sqlite3.Connection):
        """A descending Goal's `pace` is legitimately negative -- the
        formula's sign is deliberately not normalised away, exactly as
        `progress`'s denominator goes negative for a descending Goal
        (LVTM-0011). Its *magnitude* still steepens as you fall behind,
        the same as the ascending case above."""
        goal_id = _measured_goal(conn, start=2000, target=1800, target_date=date(2026, 11, 10))
        add_reading(conn, goal_id, 1900, date(2026, 9, 1), date(2026, 9, 1), source=Source.SCRIPT)  # 10 lbs (100 scaled) left

        early_pace = pace(conn, goal_id, date(2026, 9, 1))  # ~70 days left
        late_pace = pace(conn, goal_id, date(2026, 10, 31))  # ~10 days left, same 100 left

        assert early_pace == Fraction(-10)  # -1.0 lb/week
        assert late_pace == Fraction(-70)  # -7.0 lb/week -- steeper in magnitude
        assert abs(late_pace) > abs(early_pace)

    def test_pace_is_none_exactly_on_the_target_date(self, conn: sqlite3.Connection):
        """Zero runway left -- there is no "per week" left to compute,
        matching an overdue Goal's `None` rather than raising."""
        goal_id = _measured_goal(conn, start=2000, target=1800, target_date=date(2026, 9, 1))
        add_reading(conn, goal_id, 1900, date(2026, 9, 1), date(2026, 9, 1), source=Source.SCRIPT)
        assert pace(conn, goal_id, date(2026, 9, 1)) is None

    def test_pace_is_none_for_an_overdue_goal_rather_than_a_sign_flipped_number(
        self, conn: sqlite3.Connection
    ):
        """A negative `days_left` must not silently flip
        `(target_value - current) / days_left`'s sign into a
        plausible-looking but wrong weekly figure -- an overdue Dated
        Goal is short of target with zero runway, not on a healthy
        pace. Reproduces the reviewed HIGH finding: pre-fix, this exact
        case (100 units still needed, 14 days past target) returned a
        positive `Fraction(50)` that read as ordinary progress."""
        goal_id = _measured_goal(conn, start=2000, target=1800, target_date=date(2026, 9, 1))
        add_reading(conn, goal_id, 1900, date(2026, 9, 1), date(2026, 9, 1), source=Source.SCRIPT)
        assert pace(conn, goal_id, date(2026, 9, 15)) is None  # 14 days overdue
