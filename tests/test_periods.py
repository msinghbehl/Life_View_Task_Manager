"""Period boundary tests (LVTM-0008, LVTM-0024).

Table-driven, per the four cases: weekday-set Habit, anchored N-per-week
Habit, calendar Allowance (day/week/month), and fixed Sunday-start weeks
(Allowance weeks and the heatmap). Plus the DST spring-forward and
fall-back dates in America/Los_Angeles, which is where a period module
most often lies to you.
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from core.periods import (
    PACIFIC,
    Period,
    anchored_week_period,
    calendar_day_period,
    calendar_month_period,
    calendar_week_period,
    duration_between,
    local_midnight,
    weekday_period,
)

# ---------------------------------------------------------------------------
# Weekday-set Habit: the period is the scheduled day itself, or nothing.
# ---------------------------------------------------------------------------


def test_weekday_period_on_a_scheduled_day():
    monday = date(2026, 8, 24)
    assert monday.weekday() == 0
    period = weekday_period(monday, frozenset({0, 2, 4}))  # Mon/Wed/Fri
    assert period == Period(start=monday, end=monday)


def test_weekday_period_on_a_non_scheduled_day_is_none():
    tuesday = date(2026, 8, 25)
    assert tuesday.weekday() == 1
    assert weekday_period(tuesday, frozenset({0, 2, 4})) is None


def test_weekday_period_daily_habit_covers_all_seven_days():
    all_days = frozenset(range(7))
    for offset in range(7):
        d = date(2026, 8, 24) + timedelta(days=offset)
        assert weekday_period(d, all_days) == Period(start=d, end=d)


# ---------------------------------------------------------------------------
# N-per-week Habit: anchored 7-day week, fixed at creation, never
# reconciled to the calendar. Table-driven across all seven start
# weekdays.
# ---------------------------------------------------------------------------

# One reference week: 2026-08-24 (Mon) .. 2026-08-30 (Sun)
REFERENCE_WEEK = [date(2026, 8, 24) + timedelta(days=i) for i in range(7)]


@pytest.mark.parametrize("start_date", REFERENCE_WEEK)
def test_anchored_week_first_period_starts_on_creation_day(start_date):
    period = anchored_week_period(start_date, start_date)
    assert period.start == start_date
    assert period.end == start_date + timedelta(days=6)
    assert period.length_days == 7


@pytest.mark.parametrize("start_date", REFERENCE_WEEK)
def test_anchored_week_second_period_is_a_full_seven_days_later(start_date):
    eighth_day = start_date + timedelta(days=7)
    period = anchored_week_period(eighth_day, start_date)
    assert period.start == eighth_day
    assert period.end == eighth_day + timedelta(days=6)


@pytest.mark.parametrize("start_date", REFERENCE_WEEK)
def test_anchored_week_a_mid_period_date_resolves_to_the_same_period(start_date):
    mid = start_date + timedelta(days=3)
    period = anchored_week_period(mid, start_date)
    assert period.start == start_date
    assert period.end == start_date + timedelta(days=6)


def test_anchored_week_never_reconciles_to_a_fixed_calendar_week():
    """A Wednesday start must not be squeezed to the following Sunday —
    the whole point of anchoring (LVTM-0008)."""
    wednesday = date(2026, 8, 26)
    period = anchored_week_period(wednesday, wednesday)
    assert period.start == wednesday
    assert period.length_days == 7
    # Not clipped to end on the calendar Saturday/Sunday boundary.
    assert period.end == date(2026, 9, 1)


def test_anchored_week_rejects_a_date_before_the_anchor():
    start = date(2026, 8, 24)
    with pytest.raises(ValueError):
        anchored_week_period(start - timedelta(days=1), start)


# ---------------------------------------------------------------------------
# Allowance: calendar day / week / month.
# ---------------------------------------------------------------------------


def test_calendar_day_period_is_a_single_day():
    d = date(2026, 8, 24)
    assert calendar_day_period(d) == Period(start=d, end=d)


@pytest.mark.parametrize(
    "d,expected_start",
    [
        (date(2026, 8, 24), date(2026, 8, 23)),  # Monday -> preceding Sunday
        (date(2026, 8, 23), date(2026, 8, 23)),  # Sunday -> itself
        (date(2026, 8, 29), date(2026, 8, 23)),  # Saturday -> preceding Sunday
    ],
)
def test_calendar_week_period_starts_sunday(d, expected_start):
    period = calendar_week_period(d)
    assert period.start == expected_start
    assert period.end == expected_start + timedelta(days=6)
    assert period.start.weekday() == 6  # Sunday


@pytest.mark.parametrize("weekday_offset", range(7))
def test_calendar_week_sunday_start_for_every_day_of_week(weekday_offset):
    d = date(2026, 8, 23) + timedelta(days=weekday_offset)  # Sun..Sat
    period = calendar_week_period(d)
    assert period.start == date(2026, 8, 23)
    assert period.start.weekday() == 6


@pytest.mark.parametrize(
    "d,expected_start,expected_end",
    [
        (date(2026, 2, 15), date(2026, 2, 1), date(2026, 2, 28)),  # 28-day Feb
        (date(2026, 4, 15), date(2026, 4, 1), date(2026, 4, 30)),  # 30-day Apr
        (date(2026, 1, 15), date(2026, 1, 1), date(2026, 1, 31)),  # 31-day Jan
        (date(2026, 12, 31), date(2026, 12, 1), date(2026, 12, 31)),  # year rollover
    ],
)
def test_calendar_month_period_spans_28_30_31_days(d, expected_start, expected_end):
    period = calendar_month_period(d)
    assert period.start == expected_start
    assert period.end == expected_end


def test_calendar_month_period_handles_january_from_december_date():
    period = calendar_month_period(date(2026, 12, 5))
    assert period.start == date(2026, 12, 1)
    assert period.end == date(2026, 12, 31)


# ---------------------------------------------------------------------------
# DST — America/Los_Angeles, both transitions, 2026.
# ---------------------------------------------------------------------------

SPRING_FORWARD = date(2026, 3, 8)  # 2am -> 3am
FALL_BACK = date(2026, 11, 1)  # 2am -> 1am


def test_spring_forward_day_is_23_hours():
    start = local_midnight(SPRING_FORWARD)
    end = local_midnight(SPRING_FORWARD + timedelta(days=1))
    assert duration_between(start, end) == timedelta(hours=23)


def test_fall_back_day_is_25_hours():
    start = local_midnight(FALL_BACK)
    end = local_midnight(FALL_BACK + timedelta(days=1))
    assert duration_between(start, end) == timedelta(hours=25)


def test_ordinary_day_is_24_hours():
    start = local_midnight(date(2026, 8, 24))
    end = local_midnight(date(2026, 8, 25))
    assert duration_between(start, end) == timedelta(hours=24)


def test_naive_subtraction_of_same_tzinfo_datetimes_is_the_documented_trap():
    """Regression pin for the gotcha `duration_between` exists to avoid:
    subtracting two zoneinfo-aware datetimes that share the same tzinfo
    object silently ignores the UTC-offset change, always reporting 24h.
    If this test ever starts failing, CPython changed the behaviour and
    `duration_between`'s docstring warning should be revisited.
    """
    start = local_midnight(SPRING_FORWARD)
    end = local_midnight(SPRING_FORWARD + timedelta(days=1))
    naive_diff = end - start
    assert naive_diff == timedelta(hours=24)
    correct_diff = duration_between(start, end)
    assert correct_diff == timedelta(hours=23)
    assert naive_diff != correct_diff


def test_local_midnight_offsets_either_side_of_spring_forward():
    before = local_midnight(SPRING_FORWARD)
    after = local_midnight(SPRING_FORWARD + timedelta(days=1))
    assert before.utcoffset() == timedelta(hours=-8)  # PST
    assert after.utcoffset() == timedelta(hours=-7)  # PDT


def test_local_midnight_offsets_either_side_of_fall_back():
    before = local_midnight(FALL_BACK)
    after = local_midnight(FALL_BACK + timedelta(days=1))
    assert before.utcoffset() == timedelta(hours=-7)  # PDT
    assert after.utcoffset() == timedelta(hours=-8)  # PST


def test_local_midnight_is_pinned_to_pacific():
    dt = local_midnight(date(2026, 6, 1))
    assert dt.tzinfo is PACIFIC
    assert dt.hour == 0 and dt.minute == 0


def test_period_closes_at_returns_the_pacific_instant_after_end():
    period = Period(start=date(2026, 8, 24), end=date(2026, 8, 24))
    closes = period.closes_at()
    assert closes == local_midnight(date(2026, 8, 25))


def test_period_closes_at_across_spring_forward():
    period = Period(start=SPRING_FORWARD, end=SPRING_FORWARD)
    closes = period.closes_at()
    assert closes == local_midnight(SPRING_FORWARD + timedelta(days=1))
    assert closes.utcoffset() == timedelta(hours=-7)


def test_period_contains():
    period = Period(start=date(2026, 8, 24), end=date(2026, 8, 30))
    assert period.contains(date(2026, 8, 24))
    assert period.contains(date(2026, 8, 30))
    assert period.contains(date(2026, 8, 27))
    assert not period.contains(date(2026, 8, 23))
    assert not period.contains(date(2026, 8, 31))
