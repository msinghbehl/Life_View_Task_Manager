"""Streak computation including settled-open-period logic (ticket 37).

Holds LVTM-0024's met-wins-over-paused rule (the single copy, imported
by `core.habit_log`) and the settled-open-period logic ticket 37 needs,
keeping both out of `core.habit_log`, which is already over the 300-line
convention.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from datetime import date

from core.habits import (
    ScheduleKind,
    get_habit_or_raise,
    parse_weekdays,
    schedule_versions_for,
)
from core.period_outcomes import RawOutcome
from core.periods import Period, anchored_week_period, weekday_period
from core.day_freeze import frozen_period_intervals
from core.rest_days import period_is_rest, rest_weekdays_on
from core.versions import any_pause_covers, resolve_as_of


def live_completion_dates(conn: sqlite3.Connection, habit_id: int) -> set[str]:
    """Get the dates of all live (non-voided) completions."""
    rows = conn.execute(
        "SELECT completed_on FROM habit_completion WHERE habit_id = ? AND voided_at IS NULL",
        (habit_id,),
    ).fetchall()
    return {r["completed_on"] for r in rows}


def live_pauses(conn: sqlite3.Connection, habit_id: int) -> list[tuple[date, date | None]]:
    """Every live pause interval covering this entity -- its own pauses,
    plus each of its periods a day freeze covers ENTIRELY (tickets 83,
    127). Folded in here, at the one place pauses are loaded, so every
    fold inherits it; see `core.day_freeze.frozen_period_intervals`."""
    rows = conn.execute(
        "SELECT paused_from, paused_until FROM habit_pause "
        "WHERE habit_id = ? AND voided_at IS NULL",
        (habit_id,),
    ).fetchall()
    own = [
        (
            date.fromisoformat(r["paused_from"]),
            date.fromisoformat(r["paused_until"]) if r["paused_until"] else None,
        )
        for r in rows
    ]
    if ScheduleKind(schedule_versions_for(conn, habit_id)[0]["schedule_kind"]) is ScheduleKind.WEEKDAY_SET:
        return own + frozen_period_intervals(conn, lambda d: Period(start=d, end=d))
    anchor = date.fromisoformat(get_habit_or_raise(conn, habit_id)["anchor_date"])
    return own + frozen_period_intervals(conn, lambda d: anchored_week_period(d, anchor))


def outcome_for_period(
    was_met: bool,
    period: Period,
    pauses: Sequence[tuple[date, date | None]],
    rest_weekdays: frozenset[int] = frozenset(),
) -> RawOutcome:
    """LVTM-0024's rule in one place: **met wins over paused, always.**

    ⚠️ `rest_weekdays` (ticket 103) is checked AFTER `was_met`, exactly
    like a pause and for the identical reason — a rest day removes the
    obligation, never the reward, so something done on a Saturday still
    closes MET and still earns.

    ⚠️ It is resolved by the CALLER, as-of the period being judged, not
    read from the database here: this function stays pure, and the rule
    is versioned so "which Saturdays counted" depends on the date.

    ⚠️ Lives here, and is imported by `core.habit_log`, so there is
    exactly one statement of the rule. A second copy in this module got
    the order backwards -- testing the pause *before* the completion --
    which made a Habit that was paused today and done anyway report
    `PAUSED`, dropping the very completion ticket 37 exists to count. Two
    copies of a three-line rule is all it took."""
    if was_met:
        return RawOutcome.MET
    if any_pause_covers(period, pauses):
        return RawOutcome.PAUSED
    if period_is_rest(period, rest_weekdays):
        return RawOutcome.PAUSED
    return RawOutcome.FAILED


def has_started_by(schedule_versions: list[sqlite3.Row], as_of_date: date) -> bool:
    """Whether this Habit's schedule was in force on `as_of_date` at all.

    ⚠️ A Habit created with a **future** `start_date` has no schedule
    Version in force before it, and `core.versions.resolve_as_of` raises
    rather than returning `None` for that — correctly, since silently
    resolving to nothing is how a wrong price gets looked up. But the
    open-period readers below are called with *today* for every live
    Habit, so one future-dated Habit made them raise and took the whole
    `streak-panel` widget down with an unhandled 500: `Today`'s habit
    section, gone, until the start date arrived.

    Reproduced while archive-and-recreating an Allowance as two Habits
    starting the next day — an ordinary, supported migration.

    "Not started yet" is **nothing due**, which this module already
    models as `required = 0` and which LVTM-0022 keeps deliberately
    distinct from due-and-unmet. It is not an error, and it is certainly
    not a 500.
    """
    return date.fromisoformat(schedule_versions[0]["effective_from"]) <= as_of_date


def is_paused_on(conn: sqlite3.Connection, habit_id: int, day: date) -> bool:
    """Whether the period containing `day` is covered by a pause — this
    Habit's own, or a whole-day freeze (ticket 87). See
    `core.allowance_log.is_paused_on` for why this asks about the period
    rather than the day, and why it is independent of "met".

    ⚠️ A `weekday_set` Habit on a day it is not scheduled has no period at
    all, and that is **not** paused — it is *nothing due*, which
    LVTM-0022 keeps deliberately distinct. Reporting it as paused would
    claim a rest day the user never declared.
    """
    habit = get_habit_or_raise(conn, habit_id)
    versions = schedule_versions_for(conn, habit_id)
    if not has_started_by(versions, day):
        return False

    if ScheduleKind(versions[0]["schedule_kind"]) is ScheduleKind.WEEKDAY_SET:
        weekdays = parse_weekdays(resolve_as_of(versions, day)["weekdays"])
        period = weekday_period(day, weekdays)
        if period is None:
            return False
    else:
        period = anchored_week_period(day, date.fromisoformat(habit["anchor_date"]))
    # ⚠️ Ticket 103. The rest-day test is ORed in here rather than folded
    # into `live_pauses`, deliberately: `live_pauses` feeds
    # `any_pause_covers`, which tests OVERLAP, so a rest day added there
    # would report a whole n-per-week week as paused every single week.
    # `period_is_rest` refuses a multi-day period for exactly that reason.
    if period_is_rest(period, rest_weekdays_on(conn, period.start)):
        return True
    return any_pause_covers(period, live_pauses(conn, habit_id))


def is_open_period_settled(
    conn: sqlite3.Connection,
    habit_id: int,
    as_of_date: date,
) -> bool:
    """Whether today's still-open period is settled (ticket 37, D2).

    The verdict is already unambiguous — it cannot change — for:
    - **`weekday_set`**: as_of_date is a scheduled day AND has a live completion
    - **`n_per_week`**: the current (open) week's live completions >= n

    Returns True if the period is settled, False otherwise.
    """
    habit = get_habit_or_raise(conn, habit_id)
    schedule_versions = schedule_versions_for(conn, habit_id)
    if not has_started_by(schedule_versions, as_of_date):
        return False  # nothing is due yet, so there is nothing to settle
    schedule_kind = ScheduleKind(schedule_versions[0]["schedule_kind"])

    completions = live_completion_dates(conn, habit_id)

    if schedule_kind is ScheduleKind.WEEKDAY_SET:
        # Weekday-set: today is settled if it's a scheduled day AND has a completion
        version = resolve_as_of(schedule_versions, as_of_date)
        weekdays = parse_weekdays(version["weekdays"])
        day_period = weekday_period(as_of_date, weekdays)

        if day_period is None:
            # Today is not a scheduled day, so it's not a period
            return False

        # It's a scheduled day; it's settled if completed
        return as_of_date.isoformat() in completions

    else:
        # N-per-week: settled if current week's completions >= n
        anchor = date.fromisoformat(habit["anchor_date"])
        week_period = anchored_week_period(as_of_date, anchor)
        version = resolve_as_of(schedule_versions, week_period.start)
        target = int(version["n_per_week"])  # type: ignore[arg-type]

        met_count = sum(
            1
            for c in completions
            if week_period.start.isoformat() <= c <= week_period.end.isoformat()
        )
        return met_count >= target


def settled_open_period_outcome(
    conn: sqlite3.Connection,
    habit_id: int,
    as_of_date: date,
) -> RawOutcome | None:
    """If today's open period is settled, return its outcome; else None.

    This is the outcome to append to the closed-period sequence to include
    the settled-open period (ticket 37, D3).
    """
    if not is_open_period_settled(conn, habit_id, as_of_date):
        return None

    pauses = live_pauses(conn, habit_id)

    # Get the period that as_of_date falls into
    habit = get_habit_or_raise(conn, habit_id)
    schedule_versions = schedule_versions_for(conn, habit_id)
    schedule_kind = ScheduleKind(schedule_versions[0]["schedule_kind"])

    if schedule_kind is ScheduleKind.WEEKDAY_SET:
        version = resolve_as_of(schedule_versions, as_of_date)
        weekdays = parse_weekdays(version["weekdays"])
        day_period = weekday_period(as_of_date, weekdays)
    else:
        anchor = date.fromisoformat(habit["anchor_date"])
        day_period = anchored_week_period(as_of_date, anchor)

    # Reaching here means `is_open_period_settled` said yes, and it only
    # ever says yes because the requirement is already *met* -- a completed
    # scheduled day, or a week whose count has reached `n`. So this is the
    # was_met=True case of the shared rule, and a pause must not override
    # it (LVTM-0024).
    return outcome_for_period(True, day_period, pauses)


def current_period(
    conn: sqlite3.Connection, habit_id: int, as_of_date: date
) -> Period | None:
    """The period `as_of_date` falls in, or `None` when nothing is due —
    a Habit that has not started, or an unscheduled weekday.

    ⚠️ Ticket 116. Exists so the **boundary** can be shown, not just the
    progress: an n-per-week Habit's week is anchored to its own
    `start_date` (LVTM-0008), so two Habits created on different weekdays
    reset on different days, and neither matches the Sunday-start week
    that weekly Allowances and the heatmap use. That is deliberate and
    well-argued, but it was entirely invisible on screen — the row said
    `4/3` and nothing about when the 3 resets.

    ⚠️ `current_period_progress` is defined in terms of THIS function
    rather than repeating the period-selection rules. Two copies of
    "which period does this date fall in" is precisely the shape of
    duplication this codebase keeps getting bitten by."""
    versions = schedule_versions_for(conn, habit_id)
    if not has_started_by(versions, as_of_date):
        return None
    if ScheduleKind(versions[0]["schedule_kind"]) is ScheduleKind.WEEKDAY_SET:
        weekdays = parse_weekdays(resolve_as_of(versions, as_of_date)["weekdays"])
        return weekday_period(as_of_date, weekdays)
    habit = get_habit_or_raise(conn, habit_id)
    return anchored_week_period(as_of_date, date.fromisoformat(habit["anchor_date"]))


def current_period_progress(
    conn: sqlite3.Connection, habit_id: int, as_of_date: date
) -> tuple[str, int, int]:
    """`(cadence, done, required)` for the period `as_of_date` falls in.

    Exists because "streak 0" is a true but useless thing to tell someone
    who has just been to the gym. A 3-per-week Habit does not settle its
    week until the third completion (ticket 37 D2), so the streak
    correctly reads 0 all the way through — and the user reads that as
    "my gym visit did not register". `1 of 3 this week` says what is
    actually happening.

    `cadence` is `"day"` or `"week"`, and is also what lets the UI group
    daily and weekly commitments apart.

    A `weekday_set` day that is not scheduled returns `required = 0` —
    nothing is due, which is different from due-and-unmet (LVTM-0022's
    own distinction) and must not be drawn as an unfinished obligation.
    """
    get_habit_or_raise(conn, habit_id)  # raises for an unknown Habit
    versions = schedule_versions_for(conn, habit_id)
    completions = live_completion_dates(conn, habit_id)

    if not has_started_by(versions, as_of_date):
        # `required = 0` — nothing due, the same answer an unscheduled
        # weekday gives. The cadence still comes from the real schedule
        # so the UI groups the row under the heading it will live in.
        return (
            "day"
            if ScheduleKind(versions[0]["schedule_kind"]) is ScheduleKind.WEEKDAY_SET
            else "week",
            0,
            0,
        )

    if ScheduleKind(versions[0]["schedule_kind"]) is ScheduleKind.WEEKDAY_SET:
        if current_period(conn, habit_id, as_of_date) is None:
            return "day", 0, 0
        return "day", (1 if as_of_date.isoformat() in completions else 0), 1

    week = current_period(conn, habit_id, as_of_date)
    assert week is not None  # n-per-week always has a period once started
    required = int(resolve_as_of(versions, week.start)["n_per_week"])  # type: ignore[arg-type]
    done = sum(
        1
        for c in completions
        if week.start.isoformat() <= c <= week.end.isoformat()
    )
    return "week", done, required
