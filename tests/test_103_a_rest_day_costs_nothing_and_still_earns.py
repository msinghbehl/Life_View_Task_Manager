"""A standing rest day (ticket 103).

> *"I want saturday's to be a rest day or chill day where I won't get
> penalised for not completing my tasks or habits or allowances ... I
> still want to see if I can do some of the things this day and earn
> experience from it."*

⚠️ **The reward half needed no new code.** LVTM-0024's "met wins over
paused" already decides a met period is MET even when a pause covers it.
Measured before building:

    FROZEN day, NOT done     -> paused, earned  0, forgone 0, no break
    FROZEN day, done anyway  -> met,    earned 10, forgone 0, no break

⚠️ **The penalty half is where a rest day parts company with a freeze,
and this is the reason it is a separate concept rather than a loop over
`freeze_day`.** `any_pause_covers` tests OVERLAP, so one frozen day
pauses the whole period containing it:

    3-per-week Habit, 0 of 3 done, one Saturday frozen -> paused

Defensible for a one-off. Applied every Saturday it is ruinous: every
week contains one, so every n-per-week Habit and every weekly/monthly
Allowance would be permanently excused and could never be owed again.

So a rest day excuses only a period that **is** that day.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from core.allowance_log import AllowancePeriod, Direction, period_outcomes_for as allowance_outcomes
from core.allowances import create_allowance
from core.economy.habit_units import fold_habit_economy
from core.entries import create_entry
from core.habit_log import ScheduleKind, log_completion, period_outcomes_for
from core.habits import create_habit
from core.rest_days import rest_weekdays_on, set_rest_days
from core.sources import Source
from core.units import Unit

SAT = date(2026, 9, 26)          # a Saturday
SUN = date(2026, 9, 27)
RULE_FROM = date(2026, 9, 1)
SATURDAY = 5


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


@pytest.fixture
def saturdays_off(conn: sqlite3.Connection) -> None:
    set_rest_days(conn, {SATURDAY}, RULE_FROM, source=Source.SCRIPT)


@pytest.fixture
def daily(conn: sqlite3.Connection) -> int:
    return create_habit(
        conn, _area(conn), "Evening routine", ScheduleKind.WEEKDAY_SET,
        date(2026, 9, 1), weekdays=[0, 1, 2, 3, 4, 5, 6],
    )


@pytest.fixture
def weekly(conn: sqlite3.Connection) -> int:
    return create_habit(
        conn, _area(conn), "Gym", ScheduleKind.N_PER_WEEK, date(2026, 9, 1), n_per_week=3
    )


def _saturday_outcome(conn: sqlite3.Connection, habit_id: int) -> str:
    """The verdict for the Saturday period itself, folded from Sunday so
    it has actually closed."""
    return period_outcomes_for(conn, habit_id, SUN)[-1].value


class TestNoPenalty:
    def test_a_daily_habit_missed_on_a_rest_day_does_not_fail(self, conn, saturdays_off, daily):
        assert _saturday_outcome(conn, daily) == "paused"

    def test_it_costs_no_forgone_xp_and_breaks_no_streak(self, conn, saturdays_off, daily):
        for d in range(20, 26):
            log_completion(conn, daily, date(2026, 9, d), SAT, source=Source.SCRIPT)
        fold = fold_habit_economy(conn, daily, SUN + timedelta(days=1))
        assert sum(e.xp for e in fold.forgone if e.on == SAT) == 0
        assert sum(b.xp for b in fold.breaks if b.on == SAT) == 0

    def test_without_the_rule_the_same_day_fails(self, conn, daily):
        """⚠️ The control. Without it every assertion above could pass on
        a fold that never judged the day at all."""
        assert _saturday_outcome(conn, daily) == "failed"


class TestItStillEarns:
    """⚠️ The user's actual ask, and the half that needed no new code."""

    def test_a_rest_day_done_anyway_closes_met(self, conn, saturdays_off, daily):
        log_completion(conn, daily, SAT, SAT, source=Source.SCRIPT)
        assert _saturday_outcome(conn, daily) == "met"

    def test_and_it_earns_the_same_xp_as_any_other_day(self, conn, saturdays_off, daily):
        log_completion(conn, daily, SAT, SAT, source=Source.SCRIPT)
        fold = fold_habit_economy(conn, daily, SUN + timedelta(days=1))
        assert sum(e.xp for e in fold.earned if e.on == SAT) > 0


class TestAWeekIsNotARestDay:
    """⚠️ The whole reason this is not a recurring freeze. Every week
    contains a Saturday; excusing the week would retire the commitment."""

    def test_a_weekly_habit_still_fails_a_week_it_missed(self, conn, saturdays_off, weekly):
        log_completion(conn, weekly, date(2026, 9, 22), SUN, source=Source.SCRIPT)
        assert period_outcomes_for(conn, weekly, date(2026, 9, 29))[-1].value == "failed"

    def test_a_weekly_habit_still_earns_a_week_it_met(self, conn, saturdays_off, weekly):
        for d in (22, 23, 24):
            log_completion(conn, weekly, date(2026, 9, d), SUN, source=Source.SCRIPT)
        assert period_outcomes_for(conn, weekly, date(2026, 9, 29))[-1].value == "met"

    def test_a_weekly_allowance_is_not_excused_either(self, conn, saturdays_off):
        cap = create_allowance(
            conn, _area(conn), "Private weekly cap", Direction.CAP, AllowancePeriod.WEEK,
            Unit.COUNT, 1, date(2026, 9, 1),
        )
        create_entry(conn, 3, Unit.COUNT, SAT, (cap,), SAT, source=Source.SCRIPT)
        # ⚠️ Folded from the Monday right after SAT's calendar week, so
        # `[-1]` is the week that actually contains the Saturday. A later
        # date makes `[-1]` an empty week, which a Cap trivially MEETS —
        # a green assertion that proves nothing.
        assert allowance_outcomes(conn, cap, date(2026, 9, 28))[-1].value == "failed"


class TestDayPeriodAllowancesAreExcused:
    def test_a_daily_floor_missed_on_a_rest_day_does_not_fail(self, conn, saturdays_off):
        floor = create_allowance(
            conn, _area(conn), "Fruit portions", Direction.FLOOR, AllowancePeriod.DAY,
            Unit.COUNT, 2, date(2026, 9, 1),
        )
        outcomes = allowance_outcomes(conn, floor, SUN)
        assert outcomes[-1].value == "paused"

    def test_a_daily_cap_breached_on_a_rest_day_is_still_excused(self, conn, saturdays_off):
        """A Cap is not "unfinished" — it is exceeded. The user asked for
        a day where nothing is penalised, and a Cap breach is a penalty."""
        cap = create_allowance(
            conn, _area(conn), "Calories", Direction.CAP, AllowancePeriod.DAY,
            Unit.CALORIES, 2500, date(2026, 9, 1),
        )
        create_entry(conn, 4000, Unit.CALORIES, SAT, (cap,), SAT, source=Source.SCRIPT)
        assert allowance_outcomes(conn, cap, SUN)[-1].value == "paused"


class TestTheRuleIsVersioned:
    """⚠️ LVTM-0024: the fold reads it, so it is versioned. Changing the
    rule must never re-judge a past Saturday."""

    def test_a_day_before_the_rule_took_effect_is_unaffected(self, conn):
        set_rest_days(conn, {SATURDAY}, date(2026, 9, 20), source=Source.SCRIPT)
        assert rest_weekdays_on(conn, date(2026, 9, 19)) == frozenset()
        assert rest_weekdays_on(conn, date(2026, 9, 26)) == frozenset({SATURDAY})

    def test_turning_it_off_leaves_earlier_saturdays_excused(self, conn):
        """An empty set is how the rule is switched off, and it appends
        rather than deleting — so what already happened stays true."""
        set_rest_days(conn, {SATURDAY}, date(2026, 9, 1), source=Source.SCRIPT)
        set_rest_days(conn, set(), date(2026, 9, 27), source=Source.SCRIPT)
        assert rest_weekdays_on(conn, SAT) == frozenset({SATURDAY})
        assert rest_weekdays_on(conn, date(2026, 10, 3)) == frozenset()

    def test_an_out_of_range_weekday_is_refused(self, conn):
        with pytest.raises(ValueError, match="out of range"):
            set_rest_days(conn, {7}, RULE_FROM, source=Source.SCRIPT)

    def test_no_rule_at_all_means_no_rest_days(self, conn):
        assert rest_weekdays_on(conn, SAT) == frozenset()


class TestTheRoute:
    def test_it_lands_at_the_next_boundary_not_today(self, conn, client_factory):
        """⚠️ CLAUDE.md's "a change lands at the next boundary" rule.
        Flipping today's rule at 3pm would re-judge hours already lived
        under the old one."""
        client = client_factory(today=SAT)
        r = client.put("/rest-days", json={"weekdays": [SATURDAY]})
        assert r.status_code == 201, r.text
        assert r.json()["effective_from"] == SUN.isoformat()

    def test_a_past_effective_from_is_refused(self, conn, client_factory):
        r = client_factory(today=SAT).put(
            "/rest-days", json={"weekdays": [SATURDAY], "effective_from": "2026-09-20"}
        )
        assert r.status_code == 400
        assert "not in the future" in r.json()["detail"]

    def test_get_reports_what_is_in_force(self, conn, client_factory, saturdays_off):
        body = client_factory(today=SAT).get("/rest-days").json()
        assert body["weekdays"] == [SATURDAY]
        assert body["names"] == ["Sat"]
        assert body["today_is_rest"] is True

    def test_get_on_a_non_rest_day_says_so(self, conn, client_factory, saturdays_off):
        assert client_factory(today=SUN).get("/rest-days").json()["today_is_rest"] is False
