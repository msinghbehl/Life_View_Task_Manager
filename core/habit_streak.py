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
from core.versions import any_pause_covers, resolve_as_of


def live_completion_dates(conn: sqlite3.Connection, habit_id: int) -> set[str]:
    """Get the dates of all live (non-voided) completions."""
    rows = conn.execute(
        "SELECT completed_on FROM habit_completion WHERE habit_id = ? AND voided_at IS NULL",
        (habit_id,),
    ).fetchall()
    return {r["completed_on"] for r in rows}


def live_pauses(conn: sqlite3.Connection, habit_id: int) -> list[tuple[date, date | None]]:
    """Get all live (non-voided) pause intervals."""
    rows = conn.execute(
        "SELECT paused_from, paused_until FROM habit_pause "
        "WHERE habit_id = ? AND voided_at IS NULL",
        (habit_id,),
    ).fetchall()
    return [
        (
            date.fromisoformat(r["paused_from"]),
            date.fromisoformat(r["paused_until"]) if r["paused_until"] else None,
        )
        for r in rows
    ]


def outcome_for_period(
    was_met: bool, period: Period, pauses: Sequence[tuple[date, date | None]]
) -> RawOutcome:
    """LVTM-0024's rule in one place: **met wins over paused, always.**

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
    return RawOutcome.FAILED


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
