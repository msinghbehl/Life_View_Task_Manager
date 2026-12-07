"""Which days a Change set may backfill (ticket 171 D1): before `today`,
since today's capture is the bot's job, and not before the thing existed."""
from __future__ import annotations

import sqlite3
from datetime import UTC, date, datetime

from core.allowances import bound_versions_for
from core.goals import get_goal_or_raise
from core.habits import schedule_versions_for
from core.periods import today_pacific


def _refuse_unless_open(day: date, starts: date, what: str, today: date) -> None:
    if day >= today:
        raise ValueError(f"a backfill is for a day before today ({today}), not {day}")
    if day < starts:
        raise ValueError(f"{what} starts {starts}; {day} is before it")


def habit_day(conn: sqlite3.Connection, habit_id: int, day: date, today: date) -> None:
    starts = date.fromisoformat(schedule_versions_for(conn, habit_id)[0]["effective_from"])
    _refuse_unless_open(day, starts, f"habit {habit_id}", today)


def entry_day(conn: sqlite3.Connection, allowance_ids: tuple[int, ...], day: date, today: date) -> None:
    for allowance_id in allowance_ids:
        starts = date.fromisoformat(bound_versions_for(conn, allowance_id)[0]["effective_from"])
        _refuse_unless_open(day, starts, f"allowance {allowance_id}", today)


def reading_day(conn: sqlite3.Connection, goal_id: int, day: date, today: date) -> None:
    """A Goal starts on the Pacific day it was created."""
    created = datetime.fromisoformat(get_goal_or_raise(conn, goal_id)["created_at"].replace("Z", "+00:00"))
    starts = today_pacific(created if created.tzinfo else created.replace(tzinfo=UTC))
    _refuse_unless_open(day, starts, f"goal {goal_id}", today)
