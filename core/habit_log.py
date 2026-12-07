"""Habit Completions, Pauses, and the read-side folds (ticket 24).

Split out of `core.habits` purely to keep each file under this project's
~300-line convention -- see that module's docstring. Nothing here stores
a streak, a shield count or an outcome; every read folds
`period_outcomes_for` through `core.period_outcomes.fold_period_outcomes`
fresh (LVTM-0006). That includes the Best: it is the fold of the log as
it stands now, with no stored peak behind it (LVTM-0040, superseding
LVTM-0027). `habit.best_streak` the column is dead and never read or
written.

⚠️ **Coaching-note-regeneration wiring (tickets 27/30), via
`core.repair_hooks`.** `log_completion`/`void_completion` call
`core.repair_hooks.on_backfill`/`on_correction`, each queuing that date's
month for a coaching-note regeneration. `add_pause`/`void_pause` call
`on_pause_change` instead, which queues the same regeneration over the
Pause's span. See `core.repair_hooks`'s own module docstring for why it,
not this module, holds the deferred import of `core.economy.level`.

⚠️ No wall-clock calls anywhere in this module -- every function that
needs "today" takes it as an explicit `today`/`as_of_date` parameter.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.habits import (
    ScheduleKind,
    get_habit_or_raise,
    get_live_habit_or_raise,
    parse_weekdays,
    schedule_versions_for,
)
from core.habit_streak import (
    live_completion_dates as _live_completion_dates,
    live_pauses as _live_pauses,
    outcome_for_period as _outcome_for_period,
    settled_open_period_outcome,
)
from core.period_outcomes import RawOutcome, fold_period_outcomes
from core.periods import anchored_week_period, weekday_period
from core.repair_hooks import on_backfill, on_correction, on_pause_change
from core.rest_days import rest_weekdays_on
from core.sources import Source
from core.versions import resolve_as_of

# ---------------------------------------------------------------------------
# Completions
# ---------------------------------------------------------------------------


def log_completion(
    conn: sqlite3.Connection,
    habit_id: int,
    completed_on: date,
    today: date,
    *,
    source: Source,
) -> int:
    """Record a Completion for `completed_on` -- domain truth and (phase
    5) the economy's only record of that night.

    An ordinary write if `completed_on` falls in the still-open current
    period; a **Backfill** if it lands in an already-closed one -- needs
    no separate mechanism (LVTM-0025): appending the row is enough, and
    the next fold sees it. Either way the Best is simply the fold of the
    log as it now stands (LVTM-0040)."""
    get_live_habit_or_raise(conn, habit_id)
    if completed_on > today:
        raise ValueError("cannot log a Habit completion for a future date")

    existing = conn.execute(
        "SELECT id FROM habit_completion WHERE habit_id = ? AND completed_on = ? "
        "AND voided_at IS NULL",
        (habit_id, completed_on.isoformat()),
    ).fetchone()
    if existing is not None:
        raise ValueError(f"habit {habit_id} already has a live completion on {completed_on}")

    cursor = conn.execute(
        "INSERT INTO habit_completion (habit_id, completed_on, source) VALUES (?, ?, ?)",
        (habit_id, completed_on.isoformat(), source.value),
    )
    completion_id = cursor.lastrowid
    if completion_id is None:
        raise RuntimeError("INSERT into habit_completion did not produce a row id")
    conn.commit()

    on_backfill(conn, today, completed_on)
    return completion_id


def void_completion(conn: sqlite3.Connection, habit_id: int, completed_on: date, today: date) -> None:
    """Void a mis-logged Completion (LVTM-0002/CONTEXT.md "Void") --
    never hard-deleted, and the fold skips it from here on.

    Routed through the Correction hook: voiding asserts this Completion
    should never have counted at all -- "the past was different"
    (LVTM-0025). The Best is a fold of the log (LVTM-0040), so a void
    lowers it exactly as far as the log says."""
    row = conn.execute(
        "SELECT id FROM habit_completion WHERE habit_id = ? AND completed_on = ? "
        "AND voided_at IS NULL",
        (habit_id, completed_on.isoformat()),
    ).fetchone()
    if row is None:
        raise ValueError(f"no live completion for habit {habit_id} on {completed_on}")

    conn.execute(
        "UPDATE habit_completion SET voided_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') "
        "WHERE id = ?",
        (row["id"],),
    )
    conn.commit()
    on_correction(conn, today, completed_on)


# ---------------------------------------------------------------------------
# Pauses
# ---------------------------------------------------------------------------


def add_pause(
    conn: sqlite3.Connection,
    habit_id: int,
    paused_from: date,
    paused_until: date | None,
    today: date,
    reason: str | None = None,
    *,
    source: Source,
) -> int:
    """Append a Pause interval (CONTEXT.md "Pause") -- never a column,
    so a second holiday never erases the first. `paused_until is None`
    pauses indefinitely.

    ⚠️ `reason` is recorded and displayed, NEVER folded (ticket 98). It
    is self-reported justification written by the only reader, so
    LVTM-0014's refusal to price a self-reported magnitude applies to it
    unchanged. What keeps a freeze honest is the clock (`paused_from`
    must not be in the past -- enforced at the route, mirroring
    `core.day_freeze`) and the visible count (`pause_days_in_window`),
    not the sentence typed into it.

    `source` is keyword-only with no default, ticket 58's convention: a
    caller that has not thought about which surface it is must not be
    able to write one by omission."""
    get_live_habit_or_raise(conn, habit_id)
    if paused_until is not None and paused_until < paused_from:
        raise ValueError("paused_until must not precede paused_from")

    cursor = conn.execute(
        "INSERT INTO habit_pause (habit_id, paused_from, paused_until, reason, source) "
        "VALUES (?, ?, ?, ?, ?)",
        (
            habit_id,
            paused_from.isoformat(),
            paused_until.isoformat() if paused_until else None,
            reason.strip() if reason and reason.strip() else None,
            source.value,
        ),
    )
    pause_id = cursor.lastrowid
    if pause_id is None:
        raise RuntimeError("INSERT into habit_pause did not produce a row id")
    conn.commit()

    on_pause_change(
        conn, today, paused_from, (paused_until + timedelta(days=1)) if paused_until else today
    )
    return pause_id


def void_pause(conn: sqlite3.Connection, habit_id: int, pause_id: int, today: date) -> None:
    """Void a Pause interval -- never hard-deleted.

    Voiding a Pause asserts the interval should never have covered these
    periods at all, which can turn a previously `paused` period into
    `failed`; the Best, a fold (LVTM-0040), follows the log."""
    row = conn.execute(
        "SELECT * FROM habit_pause WHERE id = ? AND habit_id = ?", (pause_id, habit_id)
    ).fetchone()
    if row is None:
        raise ValueError(f"pause id={pause_id} not found for habit {habit_id}")
    if row["voided_at"] is not None:
        raise ValueError(f"pause id={pause_id} is already voided")

    conn.execute(
        "UPDATE habit_pause SET voided_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
        (pause_id,),
    )
    conn.commit()

    paused_from = date.fromisoformat(row["paused_from"])
    paused_until = date.fromisoformat(row["paused_until"]) if row["paused_until"] else None
    on_pause_change(
        conn, today, paused_from, (paused_until + timedelta(days=1)) if paused_until else today
    )


# ---------------------------------------------------------------------------
# Read-side folds
# ---------------------------------------------------------------------------




def period_outcomes_for(
    conn: sqlite3.Connection, habit_id: int, as_of_date: date
) -> list[RawOutcome]:
    """Every **closed** period's raw outcome, oldest first, up to (but
    never including) `as_of_date`'s own still-open period -- a period
    only counts once closed (CONTEXT.md "Streak")."""
    habit = get_habit_or_raise(conn, habit_id)
    schedule_versions = schedule_versions_for(conn, habit_id)
    first_kind = ScheduleKind(schedule_versions[0]["schedule_kind"])

    completions = _live_completion_dates(conn, habit_id)
    pauses = _live_pauses(conn, habit_id)
    creation_date = date.fromisoformat(schedule_versions[0]["effective_from"])

    outcomes: list[RawOutcome] = []

    if first_kind is ScheduleKind.WEEKDAY_SET:
        cursor = creation_date
        while cursor < as_of_date:
            version = resolve_as_of(schedule_versions, cursor)
            weekdays = parse_weekdays(version["weekdays"])
            day_period = weekday_period(cursor, weekdays)
            if day_period is not None:
                was_met = cursor.isoformat() in completions
                outcomes.append(
                    _outcome_for_period(
                        was_met, day_period, pauses,
                        rest_weekdays_on(conn, day_period.start),
                    )
                )
            cursor += timedelta(days=1)
    else:
        anchor = date.fromisoformat(habit["anchor_date"])
        week_period = anchored_week_period(creation_date, anchor)
        while week_period.end < as_of_date:
            version = resolve_as_of(schedule_versions, week_period.start)
            target = int(version["n_per_week"])  # type: ignore[arg-type]
            met_count = sum(
                1
                for c in completions
                if week_period.start.isoformat() <= c <= week_period.end.isoformat()
            )
            # ⚠️ A week is deliberately passed its rest weekdays too,
            # even though `period_is_rest` will refuse to excuse it.
            # Withholding them here would hide the rule from the one
            # place a future reader would look to check it.
            outcomes.append(
                _outcome_for_period(
                    met_count >= target, week_period, pauses,
                    rest_weekdays_on(conn, week_period.start),
                )
            )
            week_period = anchored_week_period(week_period.end + timedelta(days=1), anchor)

    return outcomes


def current_streak(conn: sqlite3.Connection, habit_id: int, as_of_date: date) -> int:
    raw = period_outcomes_for(conn, habit_id, as_of_date)
    # Ticket 37: include today's open period if settled (LVTM-0006 modified)
    settled = settled_open_period_outcome(conn, habit_id, as_of_date)
    if settled is not None:
        raw.append(settled)
    return fold_period_outcomes(raw).current_streak


def shields_held(conn: sqlite3.Connection, habit_id: int, as_of_date: date) -> int:
    raw = period_outcomes_for(conn, habit_id, as_of_date)
    return fold_period_outcomes(raw).shields_held


def best_streak(conn: sqlite3.Connection, habit_id: int, today: date) -> int:
    """The Habit's Best: the longest run of met periods in the log as it
    stands now, and nothing else (LVTM-0040). No stored peak is read, so
    a late Completion, a void or a Correction moves it whichever way the
    truth goes.

    `today` MUST be the caller's actual current date -- never an
    arbitrary past query horizon. For a real historical best as of a past
    date, call `period_outcomes_for` at that date and fold it yourself
    with `core.period_outcomes.fold_period_outcomes`.

    ⚠️ Ticket 37 (D4): the settled-open period is included, so the shown
    current streak can never read above the shown Best (both are this one
    fold)."""
    get_habit_or_raise(conn, habit_id)
    return _folded_best_with_settled_today(conn, habit_id, today)


def _folded_best_with_settled_today(conn: sqlite3.Connection, habit_id: int, as_of_date: date) -> int:
    """The best streak folded from closed periods PLUS the settled-open
    period if applicable (ticket 37 D4).

    Used by the live `best_streak()` function so it can never display
    current_streak higher than best_streak."""
    raw = period_outcomes_for(conn, habit_id, as_of_date)
    # Ticket 37: include today's open period if settled
    settled = settled_open_period_outcome(conn, habit_id, as_of_date)
    if settled is not None:
        raw.append(settled)
    return fold_period_outcomes(raw).best_streak
