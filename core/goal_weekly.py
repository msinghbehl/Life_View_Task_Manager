"""A `level` Goal's weekly average (LVTM-0041; ticket 162).

```
week        a Pacific Monday-Sunday calendar week
week_avg    the exact mean of the live Readings dated in it (a Fraction;
            rounded half-up, once, at the edge, to the Goal's scaled unit)
current     the latest COMPLETED week that has a Reading, else this week
            so far, else start_value
verdict(d)  the latest completed week ending on or before d with a Reading
```

Nothing here is stored (LVTM-0006): every call folds `goal_reading_live`.
`core.goal_readings.current_value` is the one place a `level` Goal's
`current` is read, and it reads it here.

⚠️ No wall-clock calls: "today" is always a parameter.
"""
from __future__ import annotations

import math
import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction
from typing import Literal

from core.goals import get_goal_or_raise
from core.periods import monday_week_period

Source = Literal["completed_week", "week_so_far", "start"]


@dataclass(frozen=True)
class WeeklyReading:
    value: int
    week_start: date | None
    count: int
    source: Source

    @property
    def anchor_day(self) -> date | None:
        """The Sunday that closes this week, where a pace line is read so a
        week's mean is compared like with like (LVTM-0041). `None` for a
        week so far or the start, which are read at today."""
        if self.source != "completed_week" or self.week_start is None:
            return None
        return self.week_start + timedelta(days=6)


def round_half_up(value: Fraction) -> int:
    return math.floor(value + Fraction(1, 2))


def _weeks(
    conn: sqlite3.Connection, goal_id: int, through: date | None = None
) -> dict[date, list[int]]:
    sql = "SELECT occurred_on, amount FROM goal_reading_live WHERE goal_id = ?"
    args: list[object] = [goal_id]
    if through is not None:
        sql += " AND occurred_on <= ?"
        args.append(through.isoformat())
    weeks: dict[date, list[int]] = defaultdict(list)
    for row in conn.execute(sql + " ORDER BY occurred_on, id", args):
        weeks[monday_week_period(date.fromisoformat(row["occurred_on"])).start].append(int(row["amount"]))
    return weeks


def _mean(amounts: list[int]) -> Fraction:
    return Fraction(sum(amounts), len(amounts))


def week_average(conn: sqlite3.Connection, goal_id: int, week_start: date) -> Fraction | None:
    amounts = _weeks(conn, goal_id).get(week_start)
    return _mean(amounts) if amounts else None


def _as_reading(week_start: date, amounts: list[int], source: Source) -> WeeklyReading:
    return WeeklyReading(round_half_up(_mean(amounts)), week_start, len(amounts), source)


def _latest_completed(weeks: dict[date, list[int]], before: date) -> WeeklyReading | None:
    """The latest week with a Reading whose Sunday is strictly before `before`."""
    done = [w for w in weeks if w + timedelta(days=6) < before]
    return _as_reading(max(done), weeks[max(done)], "completed_week") if done else None


def week_so_far(conn: sqlite3.Connection, goal_id: int, *, on: date) -> WeeklyReading | None:
    start = monday_week_period(on).start
    amounts = _weeks(conn, goal_id, on).get(start)
    return _as_reading(start, amounts, "week_so_far") if amounts else None


def weekly_reading(conn: sqlite3.Connection, goal_id: int, *, on: date) -> WeeklyReading:
    """A `level` Goal's `current` as of `on`, reading only Readings dated
    `<= on`. Completed = the week's Sunday is before `on`."""
    weeks = _weeks(conn, goal_id, on)
    completed = _latest_completed(weeks, on)
    if completed is not None:
        return completed
    so_far = week_so_far(conn, goal_id, on=on)
    if so_far is not None:
        return so_far
    goal = get_goal_or_raise(conn, goal_id)
    return WeeklyReading(int(goal["start_value"]), None, 0, "start")


def verdict_reading(
    conn: sqlite3.Connection, goal_id: int, due_on: date, *, today: date | None = None
) -> WeeklyReading | None:
    """The latest completed week ending on or before `due_on` that has a
    Reading, or `None`. Pass `today` to refuse a week still in progress when
    `due_on` has not yet passed."""
    weeks = _weeks(conn, goal_id, due_on)
    limit = due_on + timedelta(days=1)
    if today is not None:
        limit = min(limit, today)
    return _latest_completed(weeks, limit)


def weekly_series(conn: sqlite3.Connection, goal_id: int) -> list[WeeklyReading]:
    """Every week with a Reading, oldest first."""
    weeks = _weeks(conn, goal_id)
    return [_as_reading(w, weeks[w], "completed_week") for w in sorted(weeks)]
