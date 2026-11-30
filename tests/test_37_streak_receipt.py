"""Regression tests for ticket 37: streak receipt off-by-one bug.

The bug: a completed Habit's receipt and current_streak both report one less
than the days actually completed. The first completion reads "streak 0"
instead of "streak 1", and 7 consecutive days read "streak 6".

Implementation spec at updates/in-progress/37-ux-the-streak-receipt-is-always-one-short.md
"""
import sqlite3
from datetime import date, timedelta

from core.habit_log import current_streak, log_completion, best_streak, period_outcomes_for
from core.habits import create_habit, ScheduleKind
from core.entries import create_entry
from core.allowances import create_allowance
from core.units import Unit
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _weekday_habit(
    conn: sqlite3.Connection,
    start: date,
    weekdays: frozenset[int] = frozenset({0, 1, 2, 3, 4}),
) -> int:
    return create_habit(
        conn, _area_id(conn), "Gym", ScheduleKind.WEEKDAY_SET, start, weekdays=weekdays
    )


def _n_per_week_habit(conn: sqlite3.Connection, start: date, n: int = 3) -> int:
    return create_habit(
        conn, _area_id(conn), "Gym 3x", ScheduleKind.N_PER_WEEK, start, n_per_week=n
    )


class TestStreakReceiptFix:
    """Test 1: Day one.

    New daily Habit, completed today → receipt reads streak 1, not streak 0.
    """
    def test_day_one_reports_streak_1(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0, 1, 2, 3, 4, 5, 6})  # daily

        # No completions yet
        assert current_streak(conn, habit_id, start) == 0

        # Log first completion on day of creation
        log_completion(conn, habit_id, start, today=start, source=Source.SCRIPT)

        # Should be streak 1, not 0
        assert current_streak(conn, habit_id, start) == 1

    """Test 2: The reported case.

    Seven consecutive days, evaluated on the seventh → streak 7.
    """
    def test_seven_consecutive_days_reports_streak_7(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0, 1, 2, 3, 4, 5, 6})  # daily

        # Log 7 consecutive days
        for offset in range(7):
            day = start + timedelta(days=offset)
            log_completion(conn, habit_id, day, today=day, source=Source.SCRIPT)

        # On day 7, should be streak 7
        assert current_streak(conn, habit_id, start + timedelta(days=6)) == 7

    """Test 3: Not completed today → unchanged.

    If today has no completion, it should not count, just as before.
    """
    def test_not_completed_today_excludes_today(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0, 1, 2, 3, 4, 5, 6})  # daily

        # Log 5 days, but don't log today
        for offset in range(5):
            day = start + timedelta(days=offset)
            log_completion(conn, habit_id, day, today=day, source=Source.SCRIPT)

        # Query on day 6 (not logged) -> should still be 5
        assert current_streak(conn, habit_id, start + timedelta(days=5)) == 5

    """Test 4: n_per_week partially done.

    3-per-week Habit, 2 done this week → the open week must NOT count.
    Then log the third → it does.

    This is the critical test that separates a correct fix from "always add one".
    """
    def test_n_per_week_must_reach_threshold_to_count_open_period(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 3)  # Saturday (might need adjustment based on anchor)
        # Create a 3-per-week habit
        habit_id = _n_per_week_habit(conn, start, n=3)

        # Log 2 completions in the first week - NOT enough to meet requirement
        log_completion(conn, habit_id, start, today=start, source=Source.SCRIPT)
        log_completion(conn, habit_id, start + timedelta(days=1), today=start + timedelta(days=1), source=Source.SCRIPT)

        # On day 2, the week is still open and we haven't reached 3, so don't count it
        assert current_streak(conn, habit_id, start + timedelta(days=1)) == 0

        # Log the 3rd completion - NOW the week is met
        log_completion(conn, habit_id, start + timedelta(days=2), today=start + timedelta(days=2), source=Source.SCRIPT)

        # Now the open week should count because 3/3 is met
        assert current_streak(conn, habit_id, start + timedelta(days=2)) == 1

    """Test 5: Allowances are untouched (D1).

    An Allowance's current_streak on a met-so-far open day is unchanged.
    """
    def test_allowances_current_streak_unchanged(self, conn: sqlite3.Connection):
        from core.allowance_log import current_streak as allowance_current_streak
        from core.allowances import Direction, AllowancePeriod

        today = date(2026, 8, 3)
        allowance_id = create_allowance(
            conn,
            area_id=_area_id(conn),
            name="Test Cap",
            direction=Direction.CAP,
            period=AllowancePeriod.DAY,
            unit=Unit.USD,
            bound_amount=100,
            start_date=today,
        )

        # No entries yet - streak should be 0
        assert allowance_current_streak(conn, allowance_id, today) == 0

        # Add an entry, but day is not closed yet (it's open and we're under bound)
        create_entry(conn, amount=50, unit=Unit.USD, occurred_on=today, allowance_ids=[allowance_id], today=today, source=Source.SCRIPT)

        # Allowance still shouldn't count the open day
        # (This is unchanged behavior - we leave allowances alone per D1)
        assert allowance_current_streak(conn, allowance_id, today) == 0

    """Test 6: The heatmap does not move (D5).

    Assert mark_for_day for today is identical before and after a completion
    is logged.
    """
    def test_heatmap_does_not_count_settled_open_period(self, conn: sqlite3.Connection):
        """D5: Verify that heatmap still reads closed periods only.

        The heatmap should NOT be affected by the settled-open-period
        logic in current_streak. It reads period_outcomes_for, which
        must not include the open period.
        """
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0, 1, 2, 3, 4, 5, 6})  # daily

        # Log a completion today
        log_completion(conn, habit_id, start, today=start, source=Source.SCRIPT)

        # The period_outcomes_for should still NOT include today
        # (today is still open from period_outcomes_for's perspective)
        outcomes = period_outcomes_for(conn, habit_id, start)
        assert len(outcomes) == 0  # No closed periods yet

        # But current_streak should include today (because it's settled)
        assert current_streak(conn, habit_id, start) == 1

    """Test 7 (D4), rewritten for LVTM-0040: the Best includes the settled
    open period, and there is no stored column behind it at all.

    Log a completion and assert best_streak() reports the open period's
    live number at once, with the dead habit.best_streak column never
    written (it was once the closed-period peak; it is now simply unused).
    """
    def test_best_streak_counts_the_settled_open_period_and_stores_nothing(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0, 1, 2, 3, 4, 5, 6})  # daily

        # Log first completion on day of creation
        log_completion(conn, habit_id, start, today=start, source=Source.SCRIPT)

        # The dead column is never written
        habit = conn.execute("SELECT best_streak FROM habit WHERE id = ?", (habit_id,)).fetchone()
        assert habit["best_streak"] == 0

        # The fold reports 1
        assert best_streak(conn, habit_id, start) == 1

        # Next day (closing the first period), log another completion
        log_completion(conn, habit_id, start + timedelta(days=1), today=start + timedelta(days=1), source=Source.SCRIPT)

        # Still never written
        habit = conn.execute("SELECT best_streak FROM habit WHERE id = ?", (habit_id,)).fetchone()
        assert habit["best_streak"] == 0

        # And the fold reports 2
        assert best_streak(conn, habit_id, start + timedelta(days=1)) == 2


class TestOpenPeriodHonoursTheSharedRule:
    """Found by adversarial review: the open-period path had its own copy
    of LVTM-0024's verdict rule, with the order inverted."""

    def test_a_habit_paused_today_but_done_anyway_still_counts(
        self, conn: sqlite3.Connection
    ):
        """⚠️ LVTM-0024: **met wins over paused, always.**

        `core.habit_log`'s closed-period path has always honoured this.
        The open-period path tested the pause *first* and returned
        `PAUSED`, discarding a completion that had actually happened --
        reproducing ticket 37's own off-by-one for anyone who logs a Habit
        on a day they had paused it. Nothing prevents that: `log_completion`
        does not consult pauses.

        The control assertion matters as much as the subject: the same
        situation one day later, once the period has closed, must give the
        same answer. If the two paths disagree, one of them is wrong."""
        from core.habit_log import add_pause

        start = date(2026, 8, 3)  # Monday
        habit_id = create_habit(
            conn, _area_id(conn), "Stretch", ScheduleKind.WEEKDAY_SET,
            start, weekdays=frozenset(range(7)),
        )
        add_pause(conn, habit_id, start, start, start, source=Source.SCRIPT)
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)

        # Closed-period control: asked the next day, the pause loses to the
        # completion and the period reads MET.
        assert period_outcomes_for(conn, habit_id, start + timedelta(days=1))[0].value == "met"

        # The open period, asked on the day itself, must agree.
        assert current_streak(conn, habit_id, start) == 1, (
            "a paused-but-completed day must count, exactly as it does once closed"
        )

    def test_the_verdict_rule_has_exactly_one_implementation(self):
        """The inversion above was possible only because the three-line
        rule existed twice. `core.habit_log` must import it, not restate
        it -- a second copy is what this test exists to prevent."""
        import inspect

        from core import habit_log, habit_streak

        assert habit_log._outcome_for_period is habit_streak.outcome_for_period
        assert "def outcome_for_period" not in inspect.getsource(habit_log)
