"""A weekly Habit says when its week resets (ticket 116).

> *"Does allowance and habit sections follow different weeks? It feels
> like habits includes sunday in it's week but allowances resets on
> sunday?"*

They do, and the observation was exactly right. On Sunday 2026-10-04:

    HABITS             week  Mon 09-28 .. Sun 10-04   <- last day
    WEEKLY ALLOWANCES  week  Sun 10-04 .. Sat 10-10   <- first day

⚠️ **This is deliberate** (LVTM-0008). An n-per-week Habit reconciles
against nothing outside the app, so its week is anchored to its own
`start_date` — otherwise starting a 3x/week Habit on a Wednesday gives a
four-day first period that still demands three sessions. An Allowance
week reconciles against a calendar, a statement and a paycheck, so it is
fixed and Sunday-start.

⚠️ **The defect was that none of it was visible.** The row read `4/3`
with no hint of when the 3 resets, so a considered design read as a bug —
and the user doubted the system rather than the screen.
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.habit_log import ScheduleKind
from core.habit_streak import current_period, current_period_progress
from core.habits import create_habit
from core.periods import calendar_week_period

SUNDAY = date(2026, 10, 4)


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


def _weekly(conn: sqlite3.Connection, name: str, start: date) -> int:
    return create_habit(conn, _area(conn), name, ScheduleKind.N_PER_WEEK, start, n_per_week=3)


class TestTheTwoWeeksReallyDoDiffer:
    def test_a_monday_habit_week_ends_on_sunday(self, conn):
        h = _weekly(conn, "Gym", date(2026, 9, 7))  # a Monday
        period = current_period(conn, h, SUNDAY)
        assert period is not None
        assert (period.start, period.end) == (date(2026, 9, 28), SUNDAY)
        assert period.start.strftime("%A") == "Monday"

    def test_the_allowance_week_starts_on_that_same_sunday(self):
        week = calendar_week_period(SUNDAY)
        assert (week.start, week.end) == (SUNDAY, date(2026, 10, 10))
        assert week.start.strftime("%A") == "Sunday"

    def test_two_habits_started_on_different_weekdays_reset_differently(self, conn):
        """⚠️ The latent hazard. Six Habits created the same day are in
        lockstep by luck, not design — the next one created on a Thursday
        runs Thu..Wed and matches nothing else on the page."""
        monday = _weekly(conn, "Gym", date(2026, 9, 7))
        thursday = _weekly(conn, "Swim", date(2026, 10, 1))
        assert current_period(conn, monday, SUNDAY).start.strftime("%A") == "Monday"
        assert current_period(conn, thursday, SUNDAY).start.strftime("%A") == "Thursday"


class TestOneImplementationOfTheBoundary:
    """⚠️ `current_period_progress` is defined in terms of
    `current_period`. Two copies of "which period does this date fall in"
    is the duplication this codebase keeps getting bitten by."""

    def test_progress_and_period_agree_for_a_weekly_habit(self, conn):
        h = _weekly(conn, "Gym", date(2026, 9, 7))
        cadence, _, _ = current_period_progress(conn, h, SUNDAY)
        period = current_period(conn, h, SUNDAY)
        assert cadence == "week"
        assert (period.end - period.start).days == 6

    def test_a_daily_habit_period_is_one_day(self, conn):
        h = create_habit(
            conn, _area(conn), "Brush", ScheduleKind.WEEKDAY_SET, date(2026, 9, 7),
            weekdays=[0, 1, 2, 3, 4, 5, 6],
        )
        period = current_period(conn, h, SUNDAY)
        assert period.start == period.end == SUNDAY

    def test_an_unscheduled_weekday_has_no_period(self, conn):
        """`None`, not a zero-length period — nothing is due, which
        LVTM-0022 keeps distinct from due-and-unmet."""
        h = create_habit(
            conn, _area(conn), "Weekdays only", ScheduleKind.WEEKDAY_SET,
            date(2026, 9, 7), weekdays=[0, 1, 2, 3, 4],
        )
        assert current_period(conn, h, SUNDAY) is None          # Sunday
        assert current_period(conn, h, date(2026, 10, 5)) is not None  # Monday

    def test_a_habit_that_has_not_started_has_no_period(self, conn):
        h = _weekly(conn, "Future", date(2026, 11, 1))
        assert current_period(conn, h, SUNDAY) is None


class TestTheWidgetCarriesIt:
    def test_a_weekly_row_reports_when_it_resets(self, conn, client_factory):
        """⚠️ The whole feature. Without this reaching a surface the user
        reads, the difference stays invisible and keeps reading as a bug."""
        _weekly(conn, "Gym", date(2026, 9, 7))
        r = client_factory(today=SUNDAY).get(
            "/widgets/streak-panel?all_areas=true&entity_kind=habit&window=today"
        )
        assert r.status_code == 200, r.text
        row = next(i for i in r.json()["items"] if i["name"] == "Gym")
        assert row["period_end"] == "2026-10-04"
        assert row["period_resets_on"] == "2026-10-05"   # the Monday

    def test_a_not_yet_started_habit_carries_no_boundary(self, conn, client_factory):
        _weekly(conn, "Future", date(2026, 11, 1))
        r = client_factory(today=SUNDAY).get(
            "/widgets/streak-panel?all_areas=true&entity_kind=habit&window=today"
        )
        row = next(i for i in r.json()["items"] if i["name"] == "Future")
        assert "period_resets_on" not in row


class TestCreationNamesTheAnchor:
    """⚠️ `anchor_date` is written once from `start_date` and nothing
    edits it, so the week a Habit runs on is decided by which day you
    happened to create it — forever. LVTM-0029 requires a creation prompt
    to name every permanent field in full, and this one was not named."""

    def test_an_n_per_week_habit_reports_its_reset_day(self, conn):
        from core.habits import week_anchor_notice

        notice = week_anchor_notice(conn, ScheduleKind.N_PER_WEEK, date(2026, 10, 1))
        assert notice is not None
        assert notice.resets_on == "Thursday"

    def test_it_flags_a_mismatch_with_the_habits_already_there(self, conn):
        from core.habits import week_anchor_notice

        _weekly(conn, "Gym", date(2026, 9, 7))      # Monday
        _weekly(conn, "Walk", date(2026, 9, 7))     # Monday
        notice = week_anchor_notice(conn, ScheduleKind.N_PER_WEEK, date(2026, 10, 1))
        assert notice.differs is True
        assert notice.others_reset_on == "Monday"
        assert set(notice.conflicting) == {"Gym", "Walk"}

    def test_a_matching_anchor_is_not_flagged(self, conn):
        """⚠️ Telling someone their new Habit agrees with everything is
        noise, and noise is how a real warning stops being read."""
        from core.habits import week_anchor_notice

        _weekly(conn, "Gym", date(2026, 9, 7))      # Monday
        notice = week_anchor_notice(conn, ScheduleKind.N_PER_WEEK, date(2026, 10, 5))
        assert notice.resets_on == "Monday"
        assert notice.differs is False

    def test_the_first_weekly_habit_conflicts_with_nothing(self, conn):
        from core.habits import week_anchor_notice

        notice = week_anchor_notice(conn, ScheduleKind.N_PER_WEEK, date(2026, 10, 1))
        assert notice.differs is False
        assert notice.others_reset_on is None

    def test_a_weekday_set_habit_has_no_anchor_to_report(self, conn):
        """A weekday-set Habit has no week to anchor, and an Allowance's
        week is fixed and Sunday-start — neither can drift (LVTM-0008)."""
        from core.habits import week_anchor_notice

        assert week_anchor_notice(conn, ScheduleKind.WEEKDAY_SET, date(2026, 10, 1)) is None

    def test_the_bot_prompt_names_the_week_and_the_mismatch(self, conn):
        from bot_ops.execute_creates import build_create_confirmation
        from bot_ops.operations import CommitmentKind, CreateOperation

        _weekly(conn, "Gym", date(2026, 9, 7))      # Monday
        op = CreateOperation(
            commitment_kind=CommitmentKind.HABIT,
            name="Swim",
            area_id=_area(conn),
            schedule_kind=ScheduleKind.N_PER_WEEK.value,
            n_per_week=3,
        )
        prompt = build_create_confirmation(conn, op, proposed_date=date(2026, 10, 1)).prompt_text
        assert "resets Thursdays" in prompt
        assert "Monday" in prompt and "line up" in prompt

    def test_the_prompt_stays_quiet_when_the_anchor_agrees(self, conn):
        from bot_ops.execute_creates import build_create_confirmation
        from bot_ops.operations import CommitmentKind, CreateOperation

        _weekly(conn, "Gym", date(2026, 9, 7))      # Monday
        op = CreateOperation(
            commitment_kind=CommitmentKind.HABIT,
            name="Swim",
            area_id=_area(conn),
            schedule_kind=ScheduleKind.N_PER_WEEK.value,
            n_per_week=3,
        )
        prompt = build_create_confirmation(conn, op, proposed_date=date(2026, 10, 5)).prompt_text
        assert "resets Mondays" in prompt
        assert "line up" not in prompt
