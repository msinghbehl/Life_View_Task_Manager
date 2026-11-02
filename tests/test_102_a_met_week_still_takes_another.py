"""A satisfied week still accepts another completion (ticket 102).

> *"It doesn't allow me to mark it once it's filled for this week ... the
> gym and 5000+ steps and others are done for the week, I am not able to
> add another count for them, I went to gym on fri and did 5000+ steps,
> went to office 5 times this week but I can't seem to add these after
> the counter filled since it's check marked."*

`CommitmentsByPeriod` derived the tick from the PERIOD:

    const complete = !notDue && done >= required;
    <HabitTick done={complete} ... />

and `HabitTick` toggles — `done ? untick : tick`. For a daily Habit
"this period is satisfied" and "I did one today" are the same sentence,
which is why that held up for so long. For a 3-per-week Habit sitting at
3/3 they are different sentences, and the consequences compound:

1. the tick rendered as **done on a day nothing was logged**;
2. its click therefore ran `untick`, not `tick`;
3. so a fourth gym session could not be recorded **at all**;
4. and the untick it did run targeted a day with no completion.

⚠️ None of this was a domain restriction. `log_completion` refuses only a
second completion on the *same day*, and `core.economy.habit_units`
already prices an n-per-week overshoot at `min(actual, target)` —
LVTM-0014's "recorded and displayed but never priced". The data model
always allowed 4/3; only the UI could not say it.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from core.habit_log import ScheduleKind, log_completion, void_completion
from core.habits import create_habit
from core.sources import Source

# ⚠️ Weeks here are ANCHORED to the Habit's own start_date, not to
# Monday (`core.habit_streak.anchored_week_period`). With an anchor of
# Tue 2026-09-01 the week runs Tue 09-22 .. Mon 09-28, so 09-28 is the
# one day in it with six usable past days behind it. Picking a mid-week
# date instead silently straddles the boundary and the fixture logs
# completions into the PREVIOUS week — which is exactly how the first
# draft of this file failed.
TODAY = date(2026, 9, 28)


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


@pytest.fixture
def gym(conn: sqlite3.Connection) -> int:
    return create_habit(
        conn, _area(conn), "Gym", ScheduleKind.N_PER_WEEK, date(2026, 9, 1), n_per_week=3
    )


@pytest.fixture
def daily(conn: sqlite3.Connection) -> int:
    return create_habit(
        conn, _area(conn), "Brush (evening)", ScheduleKind.WEEKDAY_SET, date(2026, 9, 1),
        weekdays=[0, 1, 2, 3, 4, 5, 6],
    )


def _fill_the_week(conn: sqlite3.Connection, habit_id: int) -> None:
    """Three completions on days that are NOT today, so the week reads
    3/3 while today itself is untouched — the exact reported state."""
    for offset in (1, 2, 3):
        log_completion(conn, habit_id, TODAY - timedelta(days=offset), TODAY, source=Source.SCRIPT)


def _row(client, name: str) -> dict:
    r = client.get("/widgets/streak-panel?all_areas=true&entity_kind=habit&window=today")
    assert r.status_code == 200, r.text
    return next(i for i in r.json()["items"] if i["name"] == name)


class TestTheReportedState:
    def test_a_filled_week_does_not_claim_today_is_done(self, conn, gym, client_factory):
        """⚠️ The bug in one assertion. 3/3 with nothing logged today
        must not render a ticked box."""
        _fill_the_week(conn, gym)
        row = _row(client_factory(today=TODAY), "Gym")
        assert (row["period_done"], row["period_required"]) == (3, 3)
        assert row["done_today"] is False

    def test_a_fourth_completion_is_accepted(self, conn, gym, client_factory):
        """The Friday gym session that could not be logged."""
        _fill_the_week(conn, gym)
        client = client_factory(today=TODAY)
        r = client.post(f"/habits/{gym}/completions", json={"occurred_on": TODAY.isoformat()})
        assert r.status_code in (200, 201), r.text
        assert _row(client, "Gym")["done_today"] is True

    def test_the_counter_passes_the_target_rather_than_pinning(self, conn, gym, client_factory):
        """⚠️ 4/3, not 3/3. Clamping would hide the very thing the user
        could not log, and overshoot is explicitly *recorded* even though
        it is never priced (LVTM-0014)."""
        _fill_the_week(conn, gym)
        client = client_factory(today=TODAY)
        client.post(f"/habits/{gym}/completions", json={"occurred_on": TODAY.isoformat()})
        assert _row(client, "Gym")["period_done"] == 4

    def test_five_office_visits_in_a_three_per_week_habit(self, conn, gym, client_factory):
        """"went to office 5 times this week" — stated verbatim in the
        report, so asserted verbatim."""
        for offset in (0, 1, 2, 3, 4):
            log_completion(conn, gym, TODAY - timedelta(days=offset), TODAY, source=Source.SCRIPT)
        assert _row(client_factory(today=TODAY), "Gym")["period_done"] == 5


class TestDoneTodayIsAboutToday:
    def test_it_is_true_only_when_today_has_a_completion(self, conn, gym, client_factory):
        log_completion(conn, gym, TODAY, TODAY, source=Source.SCRIPT)
        assert _row(client_factory(today=TODAY), "Gym")["done_today"] is True

    def test_yesterdays_completion_does_not_count(self, conn, gym, client_factory):
        log_completion(conn, gym, TODAY - timedelta(days=1), TODAY, source=Source.SCRIPT)
        assert _row(client_factory(today=TODAY), "Gym")["done_today"] is False

    def test_a_voided_completion_stops_counting(self, conn, gym, client_factory):
        log_completion(conn, gym, TODAY, TODAY, source=Source.SCRIPT)
        void_completion(conn, gym, TODAY, TODAY)
        assert _row(client_factory(today=TODAY), "Gym")["done_today"] is False


class TestTheDailyCaseMustNotRegress:
    """⚠️ The over-correction to guard against: for a daily Habit the two
    facts genuinely do coincide, and the tick must keep working exactly
    as it did."""

    def test_an_untouched_daily_habit_reads_not_done(self, conn, daily, client_factory):
        row = _row(client_factory(today=TODAY), "Brush (evening)")
        assert row["done_today"] is False
        assert (row["period_done"], row["period_required"]) == (0, 1)

    def test_a_ticked_daily_habit_agrees_with_its_period(self, conn, daily, client_factory):
        log_completion(conn, daily, TODAY, TODAY, source=Source.SCRIPT)
        row = _row(client_factory(today=TODAY), "Brush (evening)")
        assert row["done_today"] is True
        assert row["period_done"] >= row["period_required"]


class TestWhatIsStillRefused:
    def test_two_completions_on_one_day_are_still_refused(self, conn, gym):
        """⚠️ The one real restriction, and it stays. "I went to the gym
        twice today" is not what this affordance records, and allowing it
        would let one tap-happy afternoon fabricate a whole week."""
        log_completion(conn, gym, TODAY, TODAY, source=Source.SCRIPT)
        with pytest.raises(ValueError, match="already has a live completion"):
            log_completion(conn, gym, TODAY, TODAY, source=Source.SCRIPT)

    def test_the_route_refuses_it_too(self, conn, gym, client_factory):
        client = client_factory(today=TODAY)
        client.post(f"/habits/{gym}/completions", json={"occurred_on": TODAY.isoformat()})
        r = client.post(f"/habits/{gym}/completions", json={"occurred_on": TODAY.isoformat()})
        assert r.status_code == 400, r.text
