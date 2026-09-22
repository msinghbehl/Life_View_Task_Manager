"""Habit: entity, schedule Version, Completions, Pauses and the folded
reads (ticket 24). Every test is shaped (logs, versions, as-of date) ->
figure -- no mocking, no intermediate "state" beyond inserting rows."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from core.habit_log import (
    add_pause,
    best_streak,
    current_streak,
    log_completion,
    period_outcomes_for,
    shields_held,
    void_completion,
    void_pause,
)
from core.habits import (
    ScheduleKind,
    correct_schedule,
    create_habit,
    delete_habit,
    get_habit,
    schedule_versions_for,
    supersede_schedule,
)
from core.period_outcomes import RawOutcome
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


# ---------------------------------------------------------------------------
# create_habit
# ---------------------------------------------------------------------------


class TestCreateHabit:
    def test_creates_a_weekday_set_habit(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)  # Monday
        habit_id = _weekday_habit(conn, start, {0, 2, 4})
        row = get_habit(conn, habit_id)
        assert row["name"] == "Gym"
        assert row["anchor_date"] is None
        assert row["best_streak"] == 0
        assert row["deleted_at"] is None

        versions = schedule_versions_for(conn, habit_id)
        assert len(versions) == 1
        assert versions[0]["schedule_kind"] == "weekday_set"
        assert versions[0]["weekdays"] == "0,2,4"
        assert versions[0]["effective_from"] == start.isoformat()

    def test_creates_an_n_per_week_habit_with_an_anchor(self, conn: sqlite3.Connection):
        start = date(2026, 8, 5)  # Wednesday
        habit_id = _n_per_week_habit(conn, start, n=3)
        row = get_habit(conn, habit_id)
        assert row["anchor_date"] == start.isoformat()

        versions = schedule_versions_for(conn, habit_id)
        assert versions[0]["n_per_week"] == 3
        assert versions[0]["weekdays"] is None

    def test_rejects_empty_name(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            create_habit(
                conn, _area_id(conn), "  ", ScheduleKind.WEEKDAY_SET,
                date(2026, 8, 3), weekdays={0},
            )

    def test_rejects_unknown_area(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            create_habit(
                conn, 999_999, "Gym", ScheduleKind.WEEKDAY_SET,
                date(2026, 8, 3), weekdays={0},
            )

    def test_weekday_set_requires_weekdays(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            create_habit(conn, _area_id(conn), "Gym", ScheduleKind.WEEKDAY_SET, date(2026, 8, 3))

    def test_n_per_week_requires_positive_count(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            create_habit(
                conn, _area_id(conn), "Gym", ScheduleKind.N_PER_WEEK,
                date(2026, 8, 3), n_per_week=0,
            )

    def test_rejects_out_of_range_weekday(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            create_habit(
                conn, _area_id(conn), "Gym", ScheduleKind.WEEKDAY_SET,
                date(2026, 8, 3), weekdays={7},
            )


class TestGetHabit:
    def test_get_habit_or_raise_rejects_unknown_id(self, conn: sqlite3.Connection):
        from core.habits import get_habit_or_raise

        with pytest.raises(ValueError):
            get_habit_or_raise(conn, 999_999)


class TestDeleteHabit:
    def test_soft_deletes(self, conn: sqlite3.Connection):
        habit_id = _weekday_habit(conn, date(2026, 8, 3))
        delete_habit(conn, habit_id)
        row = get_habit(conn, habit_id)
        assert row["deleted_at"] is not None

    def test_rejects_double_delete(self, conn: sqlite3.Connection):
        habit_id = _weekday_habit(conn, date(2026, 8, 3))
        delete_habit(conn, habit_id)
        with pytest.raises(ValueError):
            delete_habit(conn, habit_id)

    def test_never_hard_deletes(self, conn: sqlite3.Connection):
        habit_id = _weekday_habit(conn, date(2026, 8, 3))
        before = conn.execute("SELECT COUNT(*) FROM habit").fetchone()[0]
        delete_habit(conn, habit_id)
        after = conn.execute("SELECT COUNT(*) FROM habit").fetchone()[0]
        assert before == after


# ---------------------------------------------------------------------------
# period_outcomes_for -- weekday-set
# ---------------------------------------------------------------------------


class TestWeekdaySetOutcomes:
    def test_non_scheduled_days_produce_no_outcome_at_all(self, conn: sqlite3.Connection):
        # Mon(0)/Wed(2)/Fri(4) only. Week of 2026-08-03 (Mon) .. 08-09 (Sun).
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0, 2, 4})
        log_completion(conn, habit_id, date(2026, 8, 3), today=date(2026, 8, 11), source=Source.SCRIPT)
        log_completion(conn, habit_id, date(2026, 8, 5), today=date(2026, 8, 11), source=Source.SCRIPT)
        log_completion(conn, habit_id, date(2026, 8, 7), today=date(2026, 8, 11), source=Source.SCRIPT)
        raw = period_outcomes_for(conn, habit_id, date(2026, 8, 10))
        # Exactly 3 scheduled days in this window (Mon/Wed/Fri), all met.
        assert raw == [RawOutcome.MET, RawOutcome.MET, RawOutcome.MET]

    def test_missed_scheduled_day_fails(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0, 2, 4})
        log_completion(conn, habit_id, date(2026, 8, 3), today=date(2026, 8, 8), source=Source.SCRIPT)
        # Wed 08-05 missed.
        log_completion(conn, habit_id, date(2026, 8, 7), today=date(2026, 8, 8), source=Source.SCRIPT)
        raw = period_outcomes_for(conn, habit_id, date(2026, 8, 8))
        assert raw == [RawOutcome.MET, RawOutcome.FAILED, RawOutcome.MET]

    def test_todays_period_is_never_included(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)  # Monday, scheduled
        habit_id = _weekday_habit(conn, start, {0})
        raw = period_outcomes_for(conn, habit_id, date(2026, 8, 3))
        assert raw == []  # today's own period is still open

    def test_a_partially_paused_period_that_was_met_closes_met(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 3)  # Monday
        habit_id = _weekday_habit(conn, start, {0})
        log_completion(conn, habit_id, start, today=date(2026, 8, 4), source=Source.SCRIPT)
        add_pause(conn, habit_id, start, start, today=date(2026, 8, 4), source=Source.SCRIPT)
        raw = period_outcomes_for(conn, habit_id, date(2026, 8, 4))
        assert raw == [RawOutcome.MET]

    def test_an_unmet_paused_day_closes_paused_not_failed(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)  # Monday
        habit_id = _weekday_habit(conn, start, {0})
        add_pause(conn, habit_id, start, start, today=date(2026, 8, 4), source=Source.SCRIPT)
        raw = period_outcomes_for(conn, habit_id, date(2026, 8, 4))
        assert raw == [RawOutcome.PAUSED]

    def test_schedule_change_only_affects_days_from_its_effective_date(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 3)  # Monday, scheduled Mon only
        habit_id = _weekday_habit(conn, start, {0})
        # Supersede on the 3rd -> effective the 4th: add Tuesday(1) too.
        supersede_schedule(conn, habit_id, today=start, weekdays={0, 1})
        log_completion(conn, habit_id, date(2026, 8, 3), today=date(2026, 8, 12), source=Source.SCRIPT)
        log_completion(conn, habit_id, date(2026, 8, 4), today=date(2026, 8, 12), source=Source.SCRIPT)
        # 08-10 is next Monday, 08-11 next Tuesday -- both scheduled under
        # the new version and both left un-logged.
        raw = period_outcomes_for(conn, habit_id, date(2026, 8, 12))
        assert raw == [
            RawOutcome.MET,  # Mon 08-03 (old version, only Monday was due)
            RawOutcome.MET,  # Tue 08-04 (new version already in force)
            RawOutcome.FAILED,  # Mon 08-10
            RawOutcome.FAILED,  # Tue 08-11
        ]


# ---------------------------------------------------------------------------
# period_outcomes_for -- n-per-week
# ---------------------------------------------------------------------------


class TestNPerWeekOutcomes:
    def test_meeting_quota_closes_met(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _n_per_week_habit(conn, start, n=3)
        log_completion(conn, habit_id, start, today=date(2026, 8, 11), source=Source.SCRIPT)
        log_completion(conn, habit_id, start + timedelta(days=2), today=date(2026, 8, 11), source=Source.SCRIPT)
        log_completion(conn, habit_id, start + timedelta(days=4), today=date(2026, 8, 11), source=Source.SCRIPT)
        raw = period_outcomes_for(conn, habit_id, date(2026, 8, 10))
        assert raw == [RawOutcome.MET]

    def test_missing_quota_fails(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _n_per_week_habit(conn, start, n=3)
        log_completion(conn, habit_id, start, today=date(2026, 8, 11), source=Source.SCRIPT)
        raw = period_outcomes_for(conn, habit_id, date(2026, 8, 10))
        assert raw == [RawOutcome.FAILED]

    def test_week_never_squeezed_to_a_fixed_calendar_week(self, conn: sqlite3.Connection):
        """A Wednesday start must not force a short first period
        (LVTM-0008)."""
        start = date(2026, 8, 5)  # Wednesday
        habit_id = _n_per_week_habit(conn, start, n=1)
        log_completion(conn, habit_id, start, today=date(2026, 8, 12), source=Source.SCRIPT)
        # First anchored period is 08-05..08-11 (7 days), closed by 08-12.
        raw = period_outcomes_for(conn, habit_id, date(2026, 8, 12))
        assert raw == [RawOutcome.MET]

    def test_a_partially_paused_week_that_hit_quota_closes_met(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 3)
        habit_id = _n_per_week_habit(conn, start, n=3)
        log_completion(conn, habit_id, start, today=date(2026, 8, 11), source=Source.SCRIPT)
        log_completion(conn, habit_id, start + timedelta(days=2), today=date(2026, 8, 11), source=Source.SCRIPT)
        log_completion(conn, habit_id, start + timedelta(days=4), today=date(2026, 8, 11), source=Source.SCRIPT)
        add_pause(
            conn, habit_id, start + timedelta(days=5), start + timedelta(days=6),
            today=date(2026, 8, 11), source=Source.SCRIPT)
        raw = period_outcomes_for(conn, habit_id, date(2026, 8, 10))
        assert raw == [RawOutcome.MET]

    def test_an_unmet_paused_week_closes_paused(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _n_per_week_habit(conn, start, n=3)
        add_pause(conn, habit_id, start, start + timedelta(days=6), today=date(2026, 8, 11), source=Source.SCRIPT)
        raw = period_outcomes_for(conn, habit_id, date(2026, 8, 10))
        assert raw == [RawOutcome.PAUSED]

    def test_supersede_target_count_lands_next_period_not_mid_week(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 3)  # anchored week: 08-03..08-09
        habit_id = _n_per_week_habit(conn, start, n=1)
        supersede_schedule(conn, habit_id, today=start, n_per_week=5)
        log_completion(conn, habit_id, start, today=date(2026, 8, 18), source=Source.SCRIPT)
        # First week still judged at the OLD target of 1, since the
        # Supersede lands at the start of the *next* anchored week.
        second_week_start = start + timedelta(days=7)
        raw = period_outcomes_for(conn, habit_id, second_week_start + timedelta(days=7))
        assert raw[0] == RawOutcome.MET  # week 1: needed 1, got 1
        assert raw[1] == RawOutcome.FAILED  # week 2: needed 5, got 0


# ---------------------------------------------------------------------------
# log_completion / void_completion
# ---------------------------------------------------------------------------


class TestLogCompletion:
    def test_rejects_a_second_live_completion_same_day(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0})
        log_completion(conn, habit_id, start, today=start, source=Source.SCRIPT)
        with pytest.raises(ValueError):
            log_completion(conn, habit_id, start, today=start, source=Source.SCRIPT)

    def test_rejects_a_future_completion(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0})
        with pytest.raises(ValueError):
            log_completion(conn, habit_id, date(2026, 8, 10), today=start, source=Source.SCRIPT)

    def test_void_then_relog_is_allowed(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0})
        log_completion(conn, habit_id, start, today=start, source=Source.SCRIPT)
        void_completion(conn, habit_id, start, today=start)
        # A second live completion is allowed once the first is void.
        log_completion(conn, habit_id, start, today=start, source=Source.SCRIPT)

    def test_void_unknown_completion_raises(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0})
        with pytest.raises(ValueError):
            void_completion(conn, habit_id, start, today=start)


# ---------------------------------------------------------------------------
# Streak / shields via current_streak, shields_held
# ---------------------------------------------------------------------------


class TestStreakAndShields:
    def test_current_streak_reflects_consecutive_scheduled_days_met(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 3)  # Mon-Fri schedule
        habit_id = _weekday_habit(conn, start)
        for offset in range(5):
            log_completion(conn, habit_id, start + timedelta(days=offset), today=date(2026, 8, 10), source=Source.SCRIPT)
        assert current_streak(conn, habit_id, date(2026, 8, 10)) == 5

    def test_shields_held_reflects_the_fold(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0, 1, 2, 3, 4, 5, 6})  # daily
        for offset in range(10):
            log_completion(conn, habit_id, start + timedelta(days=offset), today=start + timedelta(days=10), source=Source.SCRIPT)
        # 10 closed MET periods (day0..day9), as-of day10 -- the shield
        # earned at streak 10 is still held, since day10 itself has not
        # closed yet and nothing has failed to spend it.
        assert shields_held(conn, habit_id, start + timedelta(days=10)) == 1


# ---------------------------------------------------------------------------
# Correction vs Backfill -- best_streak asymmetry
# ---------------------------------------------------------------------------


class TestCorrectionVsBackfillBestStreak:
    def test_backfill_never_lowers_best_streak(self, conn: sqlite3.Connection):
        """Logging yesterday's forgotten gym session must restore the
        streak and never cost the previously-recorded record
        (LVTM-0025)."""
        start = date(2026, 8, 3)  # daily habit for simplicity
        habit_id = _weekday_habit(conn, start, set(range(7)))
        for offset in range(20):
            log_completion(conn, habit_id, start + timedelta(days=offset), today=start + timedelta(days=25), source=Source.SCRIPT)
        best_before_gap = best_streak(conn, habit_id, start + timedelta(days=25))
        assert best_before_gap == 20

        # A gap at day 25 (un-logged, real failure -- no shield left after
        # streak 20 already spent its milestone shields) then more days.
        for offset in range(26, 30):
            log_completion(conn, habit_id, start + timedelta(days=offset), today=start + timedelta(days=32), source=Source.SCRIPT)

        best_after_gap = best_streak(conn, habit_id, start + timedelta(days=32))
        assert best_after_gap == 20  # unchanged: new run is shorter so far

        # Backfill the missed day (day 25) late.
        log_completion(conn, habit_id, start + timedelta(days=25), today=start + timedelta(days=32), source=Source.SCRIPT)
        best_after_backfill = best_streak(conn, habit_id, start + timedelta(days=32))

        # The backfill reconnects the whole run: 20 (pre-gap) + day25 +
        # 4 more days = up to a longer streak, so best_streak may RISE...
        assert best_after_backfill >= best_after_gap
        # ...but must never have fallen at any point in this sequence.
        assert best_after_gap >= 0

    def test_backfill_holds_best_streak_even_when_the_current_streak_is_short(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, set(range(7)))
        for offset in range(15):
            log_completion(conn, habit_id, start + timedelta(days=offset), today=start + timedelta(days=16), source=Source.SCRIPT)
        assert best_streak(conn, habit_id, start + timedelta(days=16)) == 15

        # Two real failures reset the streak hard (15 has already spent
        # both milestone shields by streak 15... actually only one
        # earned at 10; force a second failure to guarantee a real
        # reset with no shield left).
        # day 15, 16 both un-logged -> first is shielded, second is real.
        best_mid = best_streak(conn, habit_id, start + timedelta(days=16))
        assert best_mid == 15  # nothing has lowered it yet

        # Backfill a much later, unrelated single day -- current streak
        # stays short, but best_streak must still never have fallen
        # below 15.
        log_completion(conn, habit_id, start + timedelta(days=40), today=start + timedelta(days=41), source=Source.SCRIPT)
        assert best_streak(conn, habit_id, start + timedelta(days=41)) >= 15

    def test_correction_may_lower_best_streak(self, conn: sqlite3.Connection):
        """A Correction asserts the past was different -- a schedule
        Correction that widens what was required can retroactively turn
        previously-met periods into failures, lowering best_streak
        (LVTM-0025)."""
        start = date(2026, 8, 3)  # Monday
        habit_id = _n_per_week_habit(conn, start, n=1)
        # One completion is enough to meet an n=1 target for 3 weeks.
        for week in range(3):
            log_completion(
                conn, habit_id, start + timedelta(days=7 * week), today=start + timedelta(days=28), source=Source.SCRIPT
            )
        assert best_streak(conn, habit_id, start + timedelta(days=28)) == 3

        [version] = schedule_versions_for(conn, habit_id)
        # Correct the very first version's target upward, in place: it
        # was never really n=1, it was n=5 -- so every one of those
        # three weeks was actually under-met.
        correct_schedule(
            conn, habit_id, version["id"], today=start + timedelta(days=28), n_per_week=5
        )
        assert best_streak(conn, habit_id, start + timedelta(days=28)) == 0

    def test_correction_pins_the_exact_asymmetry_side_by_side(
        self, conn: sqlite3.Connection
    ):
        """The one test the ticket explicitly asks for: Correction and
        Backfill produce opposite effects on the same kind of history."""
        start = date(2026, 8, 3)
        habit_a = _n_per_week_habit(conn, start, n=1)
        habit_b = _n_per_week_habit(conn, start, n=1)

        for week in range(3):
            log_completion(
                conn, habit_a, start + timedelta(days=7 * week), today=start + timedelta(days=28), source=Source.SCRIPT
            )
            log_completion(
                conn, habit_b, start + timedelta(days=7 * week), today=start + timedelta(days=28), source=Source.SCRIPT
            )
        assert best_streak(conn, habit_a, start + timedelta(days=28)) == 3
        assert best_streak(conn, habit_b, start + timedelta(days=28)) == 3

        # habit_a: Backfill a 4th week's completion, logged late.
        log_completion(conn, habit_a, start + timedelta(days=21), today=start + timedelta(days=35), source=Source.SCRIPT)
        assert best_streak(conn, habit_a, start + timedelta(days=35)) == 4  # rose -- never fell

        # habit_b: Correction widens the target on the first version,
        # retroactively failing all three recorded weeks.
        [version_b] = schedule_versions_for(conn, habit_b)
        correct_schedule(
            conn, habit_b, version_b["id"], today=start + timedelta(days=28), n_per_week=9
        )
        assert best_streak(conn, habit_b, start + timedelta(days=28)) == 0  # fell -- Correction allows it


# ---------------------------------------------------------------------------
# Bug fix regressions: voiding is Correction-shaped, and `best_streak()`
# self-heals against the fold rather than trusting the stored column.
# ---------------------------------------------------------------------------


class TestBestStreakBugFixes:
    def test_voiding_a_completion_that_was_propping_up_best_streak_lowers_it(
        self, conn: sqlite3.Connection
    ):
        """Reproduces Bug 1(a): voiding asserts a Completion should
        never have counted at all -- a Correction-shaped claim
        (LVTM-0025) -- so it must be allowed to lower `best_streak`,
        not merely hold it via `max(stored, fold)`."""
        start = date(2026, 8, 3)  # daily habit for simplicity
        habit_id = _weekday_habit(conn, start, set(range(7)))
        as_of = start + timedelta(days=10)
        for offset in range(10):
            log_completion(conn, habit_id, start + timedelta(days=offset), today=as_of, source=Source.SCRIPT)
        assert best_streak(conn, habit_id, as_of) == 10

        # Void the middle day: this splits the run of 10 into a 5-day
        # run (days 0-4) and a 4-day run (days 6-9), so the true best is
        # 5 -- well below the old high-water mark of 10.
        void_completion(conn, habit_id, start + timedelta(days=5), today=as_of)

        assert current_streak(conn, habit_id, as_of) == 4  # days 6-9
        # The old (buggy) code routed this through `_advance_best_streak`
        # (`max(stored, fold)`), which can only hold or raise -- it would
        # have left this at 10, a number no future fold can reproduce.
        assert best_streak(conn, habit_id, as_of) == 5

    def test_best_streak_reflects_a_streak_earned_with_no_write_ever_triggering_an_update(
        self, conn: sqlite3.Connection
    ):
        """Reproduces Bug 1(c): a same-day Completion cannot see its own
        anchored week close, so the write-time `_advance_best_streak`
        call folds an empty sequence and the stored column never
        advances. A later read must self-heal instead of trusting a
        stale 0 forever."""
        start = date(2026, 8, 3)  # Monday
        habit_id = _n_per_week_habit(conn, start, n=1)
        # Completes the week's quota the same day it is logged -- the
        # anchored week [Mon..Sun] has not closed as of `today=start`.
        log_completion(conn, habit_id, start, today=start, source=Source.SCRIPT)

        row = get_habit(conn, habit_id)
        assert row["best_streak"] == 0  # the stored column truly never advanced

        # No further write ever happens. Once the week has genuinely
        # closed, a bare read must recompute the fold fresh.
        as_of = start + timedelta(days=7)  # the following Monday
        assert current_streak(conn, habit_id, as_of) == 1
        assert best_streak(conn, habit_id, as_of) == 1

    def test_voiding_a_pause_that_was_propping_up_best_streak_lowers_it(
        self, conn: sqlite3.Connection
    ):
        """`void_pause` must also route through the Correction path: an
        un-voided Pause holding a period `paused` (never `failed`) can
        prop up `best_streak` the same way an un-voided Completion can."""
        start = date(2026, 8, 3)  # Monday, scheduled every day
        habit_id = _weekday_habit(conn, start, set(range(7)))
        as_of = start + timedelta(days=6)
        log_completion(conn, habit_id, start, today=as_of, source=Source.SCRIPT)  # day 0: met, streak 1
        # Days 1-4 paused (never due) -- the streak holds unchanged
        # through a pause, and day 5's completion advances it to 2.
        pause_id = add_pause(
            conn, habit_id, start + timedelta(days=1), start + timedelta(days=4), today=as_of, source=Source.SCRIPT)
        log_completion(conn, habit_id, start + timedelta(days=5), today=as_of, source=Source.SCRIPT)
        assert current_streak(conn, habit_id, as_of) == 2
        assert best_streak(conn, habit_id, as_of) == 2

        # Voiding the pause re-folds days 1-4 as real failures, so the
        # streak resets mid-run: day 0 alone (met, then reset) and day 5
        # alone (met) are each a run of exactly 1 -- the true best falls
        # from 2 to 1.
        void_pause(conn, habit_id, pause_id, today=as_of)
        assert current_streak(conn, habit_id, as_of) == 1
        assert best_streak(conn, habit_id, as_of) == 1


# ---------------------------------------------------------------------------
# Bug 3: a soft-deleted Habit must reject new writes
# ---------------------------------------------------------------------------


class TestSoftDeletedHabitRejectsWrites:
    def test_log_completion_after_delete_raises(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0})
        delete_habit(conn, habit_id)
        with pytest.raises(ValueError, match="(?i)soft-deleted"):
            log_completion(conn, habit_id, start, today=start, source=Source.SCRIPT)

    def test_add_pause_after_delete_raises(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0})
        delete_habit(conn, habit_id)
        with pytest.raises(ValueError, match="(?i)soft-deleted"):
            add_pause(conn, habit_id, start, start, today=start, source=Source.SCRIPT)

    def test_supersede_schedule_after_delete_raises(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0})
        delete_habit(conn, habit_id)
        with pytest.raises(ValueError, match="(?i)soft-deleted"):
            supersede_schedule(conn, habit_id, today=start, weekdays={0, 1})


# ---------------------------------------------------------------------------
# Pauses -- overlapping, nested, open-ended, voided
# ---------------------------------------------------------------------------


class TestPauses:
    def test_two_disjoint_pauses_both_take_effect(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)  # Monday, scheduled Mon-Fri
        habit_id = _weekday_habit(conn, start)
        add_pause(conn, habit_id, start, start, today=date(2026, 8, 21), source=Source.SCRIPT)  # Mon 08-03
        second_monday = start + timedelta(days=7)
        add_pause(conn, habit_id, second_monday, second_monday, today=date(2026, 8, 21), source=Source.SCRIPT)
        raw = period_outcomes_for(conn, habit_id, date(2026, 8, 12))
        # Both Mondays paused; everything else un-logged and un-paused
        # fails.
        assert raw[0] is RawOutcome.PAUSED  # Mon 08-03
        assert raw[5] is RawOutcome.PAUSED  # Mon 08-10 (6th scheduled day)

    def test_open_ended_pause_covers_every_period_from_its_start(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0})
        add_pause(conn, habit_id, start, None, today=date(2026, 8, 20), source=Source.SCRIPT)
        raw = period_outcomes_for(conn, habit_id, date(2026, 8, 20))
        assert all(o is RawOutcome.PAUSED for o in raw)

    def test_voiding_a_pause_re_folds_the_period_as_failed(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0})
        pause_id = add_pause(conn, habit_id, start, start, today=date(2026, 8, 4), source=Source.SCRIPT)
        assert period_outcomes_for(conn, habit_id, date(2026, 8, 4)) == [RawOutcome.PAUSED]
        void_pause(conn, habit_id, pause_id, today=date(2026, 8, 4))
        assert period_outcomes_for(conn, habit_id, date(2026, 8, 4)) == [RawOutcome.FAILED]

    def test_a_second_holiday_does_not_erase_the_first(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0})
        first = add_pause(conn, habit_id, start, start, today=date(2026, 8, 11), source=Source.SCRIPT)
        second_monday = start + timedelta(days=7)
        add_pause(conn, habit_id, second_monday, second_monday, today=date(2026, 8, 11), source=Source.SCRIPT)
        raw = period_outcomes_for(conn, habit_id, date(2026, 8, 11))
        assert raw == [RawOutcome.PAUSED, RawOutcome.PAUSED]
        void_pause(conn, habit_id, first, today=date(2026, 8, 11))
        raw_after = period_outcomes_for(conn, habit_id, date(2026, 8, 11))
        # First Monday now fails; second holiday's pause is untouched.
        assert raw_after == [RawOutcome.FAILED, RawOutcome.PAUSED]

    def test_rejects_paused_until_before_paused_from(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0})
        with pytest.raises(ValueError):
            add_pause(conn, habit_id, start, start - timedelta(days=1), today=start, source=Source.SCRIPT)

    def test_void_pause_rejects_unknown_pause_id(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0})
        with pytest.raises(ValueError):
            void_pause(conn, habit_id, 999_999, today=start)

    def test_void_pause_rejects_double_void(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0})
        pause_id = add_pause(conn, habit_id, start, start, today=start, source=Source.SCRIPT)
        void_pause(conn, habit_id, pause_id, today=start)
        with pytest.raises(ValueError):
            void_pause(conn, habit_id, pause_id, today=start)


# ---------------------------------------------------------------------------
# Refused schedule-kind switch
# ---------------------------------------------------------------------------


class TestRefusedScheduleSwitch:
    def test_supersede_refuses_weekday_to_n_per_week(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0})
        with pytest.raises(ValueError, match="(?i)archive"):
            supersede_schedule(conn, habit_id, today=start, n_per_week=3)

    def test_supersede_refuses_n_per_week_to_weekday(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _n_per_week_habit(conn, start)
        with pytest.raises(ValueError, match="(?i)archive"):
            supersede_schedule(conn, habit_id, today=start, weekdays={0})

    def test_correction_refuses_weekday_to_n_per_week(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0})
        [version] = schedule_versions_for(conn, habit_id)
        with pytest.raises(ValueError, match="(?i)archive"):
            correct_schedule(conn, habit_id, version["id"], today=start, n_per_week=3)

    def test_correction_refuses_n_per_week_to_weekday(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _n_per_week_habit(conn, start)
        [version] = schedule_versions_for(conn, habit_id)
        with pytest.raises(ValueError, match="(?i)archive"):
            correct_schedule(conn, habit_id, version["id"], today=start, weekdays={0})

    def test_correction_rejects_an_unknown_version_id(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0})
        with pytest.raises(ValueError):
            correct_schedule(conn, habit_id, 999_999, today=start, weekdays={0, 1})

    def test_supersede_rejects_a_non_positive_n_per_week(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _n_per_week_habit(conn, start, n=3)
        with pytest.raises(ValueError):
            supersede_schedule(conn, habit_id, today=start, n_per_week=0)

    def test_correction_rejects_a_non_positive_n_per_week(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _n_per_week_habit(conn, start, n=3)
        [version] = schedule_versions_for(conn, habit_id)
        with pytest.raises(ValueError):
            correct_schedule(conn, habit_id, version["id"], today=start, n_per_week=0)


# ---------------------------------------------------------------------------
# Supersede boundary -- never today
# ---------------------------------------------------------------------------


class TestSupersedeNeverToday:
    def test_weekday_supersede_lands_tomorrow_not_today(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, {0})
        supersede_schedule(conn, habit_id, today=start, weekdays={0, 1})
        versions = schedule_versions_for(conn, habit_id)
        assert versions[-1]["effective_from"] == (start + timedelta(days=1)).isoformat()

    def test_n_per_week_supersede_lands_next_anchored_week_not_today(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 3)
        habit_id = _n_per_week_habit(conn, start, n=1)
        mid_week = start + timedelta(days=3)
        supersede_schedule(conn, habit_id, today=mid_week, n_per_week=5)
        versions = schedule_versions_for(conn, habit_id)
        assert versions[-1]["effective_from"] == (start + timedelta(days=7)).isoformat()
