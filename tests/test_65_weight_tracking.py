"""Weigh-ins capture a number, and the series charts (ticket 65).

⚠️ "Log weight" prompts for a weight because it is LINKED to the weight
Goal (`goal_link`, LVTM-0019), never because anything matches on the word
"weigh". Link a different Habit and it prompts instead, with no code
change — which is what the first test here actually pins.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from bot_ops.execute_writes import _execute_completion
from bot_ops.operations import CompletionOperation
from core.goal_progress import LinkedKind, link_to_goal
from core.goal_readings import add_reading, measured_goals_awaiting_reading
from core.goals import GoalKind, MeasureKind, create_goal
from core.habits import ScheduleKind, create_habit
from core.units import Unit
from core.sources import Source

DAY = date(2026, 9, 10)


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


def _setup(conn: sqlite3.Connection, *, link: bool = True) -> tuple[int, int]:
    habit_id = create_habit(
        conn, _area(conn), "Log weight", ScheduleKind.WEEKDAY_SET,
        date(2026, 9, 1), weekdays=frozenset(range(7)),
    )
    goal_id = create_goal(
        conn, _area(conn), "Reach target weight", GoalKind.DATED, target_date=date(2026, 12, 7),
        unit=Unit.POUNDS, measure_kind=MeasureKind.LEVEL,
        start_value=2150, target_value=2000,
    )
    if link:
        link_to_goal(conn, goal_id, LinkedKind.HABIT, habit_id)
    return habit_id, goal_id


class TestTheReceiptAsks:
    def test_a_linked_habit_asks_for_the_number(self, conn):
        habit_id, _ = _setup(conn)
        out = _execute_completion(
            conn, CompletionOperation(habit_id=habit_id, habit_name="Log weight",
                                      completed_on=DAY.isoformat()), DAY,
        )
        assert "What did it read?" in out.text
        assert "Reach target weight" in out.text
        assert "pounds" in out.text

    def test_an_unlinked_habit_never_asks(self, conn):
        """⚠️ The link is the trigger, not the name. This Habit is still
        called "Log weight"."""
        habit_id, _ = _setup(conn, link=False)
        out = _execute_completion(
            conn, CompletionOperation(habit_id=habit_id, habit_name="Log weight",
                                      completed_on=DAY.isoformat()), DAY,
        )
        assert "What did it read?" not in out.text

    def test_it_does_not_ask_twice_when_the_number_came_with_it(self, conn):
        """"weighed in, 213 lbs" writes the Reading first, so the receipt
        must not then ask for a number it already has."""
        habit_id, goal_id = _setup(conn)
        add_reading(conn, goal_id, 2130, DAY, DAY, source=Source.SCRIPT)
        out = _execute_completion(
            conn, CompletionOperation(habit_id=habit_id, habit_name="Log weight",
                                      completed_on=DAY.isoformat()), DAY,
        )
        assert "What did it read?" not in out.text

    def test_yesterdays_reading_does_not_satisfy_today(self, conn):
        """⚠️ The check is per-day. A reading on the 9th must not silence
        the 10th, or the series quietly stops growing."""
        habit_id, goal_id = _setup(conn)
        add_reading(conn, goal_id, 2130, DAY - timedelta(days=1), DAY, source=Source.SCRIPT)
        assert len(measured_goals_awaiting_reading(conn, habit_id, DAY)) == 1

    def test_a_voided_reading_reopens_the_ask(self, conn):
        """It reads `goal_reading_live`, so correcting a mis-typed weight
        by voiding it lets the day be measured again."""
        from core.goal_readings import void_reading

        habit_id, goal_id = _setup(conn)
        reading_id = add_reading(conn, goal_id, 9999, DAY, DAY, source=Source.SCRIPT)
        assert measured_goals_awaiting_reading(conn, habit_id, DAY) == []
        void_reading(conn, reading_id)
        assert len(measured_goals_awaiting_reading(conn, habit_id, DAY)) == 1
