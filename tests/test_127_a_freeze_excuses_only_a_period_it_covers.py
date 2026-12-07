"""A day freeze excuses only a period it covers entirely (ticket 127).

> *"when i try to freeze today, the weekly habits and allowances also
> freeze but for the whole week it seems"*

Ticket 83 folded a frozen day in as a one-day pause on every entity, and
`any_pause_covers` tests OVERLAP, so one frozen Thursday excused every
n-per-week Habit's whole week and every monthly Allowance's whole month.
Ticket 103 had already refused exactly that for rest days. A freeze now
follows the same rule: it removes a DAY's obligation, never a WEEK's,
unless every day of that week is frozen.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from core.allowance_log import AllowancePeriod, Direction
from core.allowance_log import current_period as allowance_period
from core.allowance_log import is_paused_on as allowance_is_paused_on
from core.allowance_log import period_outcomes_for as allowance_outcomes
from core.allowances import create_allowance
from core.day_freeze import freeze_day
from core.entries import create_entry
from core.habit_log import ScheduleKind, add_pause, period_outcomes_for
from core.habit_streak import current_period as habit_period
from core.habit_streak import is_paused_on as habit_is_paused_on
from core.habits import create_habit
from core.pause_visibility import pause_cause_on
from core.sources import Source
from core.units import Unit

START = date(2026, 9, 1)
PROBE = date(2026, 9, 17)  # a Thursday inside a closed week


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Personal'").fetchone()["id"]


def _freeze(conn: sqlite3.Connection, *days: date) -> None:
    for d in days:
        freeze_day(conn, d, min(days), source=Source.SCRIPT)


def _all_days(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


@pytest.fixture
def gym(conn: sqlite3.Connection) -> int:
    return create_habit(conn, _area(conn), "Gym", ScheduleKind.N_PER_WEEK, START, n_per_week=3)


@pytest.fixture
def daily(conn: sqlite3.Connection) -> int:
    return create_habit(
        conn, _area(conn), "Bath", ScheduleKind.WEEKDAY_SET, START, weekdays=[0, 1, 2, 3, 4, 5, 6]
    )


def _week_outcome(conn: sqlite3.Connection, habit_id: int) -> str:
    week = habit_period(conn, habit_id, PROBE)
    assert week is not None
    outcomes = period_outcomes_for(conn, habit_id, week.end + timedelta(days=1))
    return outcomes[-1].value


class TestOneFrozenDayDoesNotExcuseAWeek:
    def test_a_weekly_habit_missed_in_a_week_with_one_frozen_day_fails(self, conn, gym):
        _freeze(conn, PROBE)
        assert _week_outcome(conn, gym) == "failed"

    def test_it_is_not_shown_as_resting_on_the_frozen_day(self, conn, gym):
        _freeze(conn, PROBE)
        assert habit_is_paused_on(conn, gym, PROBE) is False
        assert pause_cause_on(conn, "habit", gym, PROBE).day_frozen is False

    def test_a_weekly_cap_breached_in_that_week_still_breaches(self, conn):
        cap = create_allowance(
            conn, _area(conn), "Weekly cap", Direction.CAP, AllowancePeriod.WEEK,
            Unit.COUNT, 1, START,
        )
        create_entry(conn, 3, Unit.COUNT, PROBE, (cap,), PROBE, source=Source.SCRIPT)
        _freeze(conn, PROBE)
        week = allowance_period(conn, cap, PROBE)
        assert allowance_outcomes(conn, cap, week.end + timedelta(days=1))[-1].value == "failed"
        assert allowance_is_paused_on(conn, cap, PROBE) is False

    def test_a_monthly_floor_is_not_excused_for_the_month(self, conn):
        floor = create_allowance(
            conn, _area(conn), "Monthly floor", Direction.FLOOR, AllowancePeriod.MONTH,
            Unit.COUNT, 2, START,
        )
        _freeze(conn, PROBE)
        assert allowance_outcomes(conn, floor, date(2026, 10, 1))[-1].value == "failed"
        assert pause_cause_on(conn, "allowance", floor, PROBE).day_frozen is False


class TestAWhollyFrozenWeekIsExcused:
    """A holiday frozen day by day still lets the week's commitments off,
    with no new mechanism: every day of the period is frozen."""

    def test_every_day_of_the_habit_week_frozen_pauses_it(self, conn, gym):
        week = habit_period(conn, gym, PROBE)
        assert week is not None
        _freeze(conn, *_all_days(week.start, week.end))
        assert _week_outcome(conn, gym) == "paused"
        assert pause_cause_on(conn, "habit", gym, PROBE).day_frozen is True

    def test_six_of_seven_days_is_not_enough(self, conn, gym):
        week = habit_period(conn, gym, PROBE)
        assert week is not None
        _freeze(conn, *_all_days(week.start, week.end - timedelta(days=1)))
        assert _week_outcome(conn, gym) == "failed"

    def test_every_day_of_the_allowance_week_frozen_pauses_it(self, conn):
        cap = create_allowance(
            conn, _area(conn), "Weekly cap", Direction.CAP, AllowancePeriod.WEEK,
            Unit.COUNT, 1, START,
        )
        create_entry(conn, 3, Unit.COUNT, PROBE, (cap,), PROBE, source=Source.SCRIPT)
        week = allowance_period(conn, cap, PROBE)
        _freeze(conn, *_all_days(week.start, week.end))
        assert allowance_outcomes(conn, cap, week.end + timedelta(days=1))[-1].value == "paused"


class TestDailyItemsAreUnchanged:
    def test_a_daily_habit_on_a_frozen_day_is_still_excused(self, conn, daily):
        _freeze(conn, PROBE)
        assert period_outcomes_for(conn, daily, PROBE + timedelta(days=1))[-1].value == "paused"
        assert habit_is_paused_on(conn, daily, PROBE) is True
        assert pause_cause_on(conn, "habit", daily, PROBE).day_frozen is True

    def test_a_daily_floor_on_a_frozen_day_is_still_excused(self, conn):
        floor = create_allowance(
            conn, _area(conn), "Water", Direction.FLOOR, AllowancePeriod.DAY,
            Unit.COUNT, 2, START,
        )
        _freeze(conn, PROBE)
        assert allowance_outcomes(conn, floor, PROBE + timedelta(days=1))[-1].value == "paused"


class TestAWeeklyItemIsStillFrozenOnItsOwn:
    """The way to let one weekly commitment off: pause it individually."""

    def test_a_per_habit_pause_still_excuses_its_week(self, conn, gym):
        add_pause(conn, gym, PROBE, PROBE, PROBE, source=Source.SCRIPT)
        assert _week_outcome(conn, gym) == "paused"
