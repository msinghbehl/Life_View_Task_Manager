"""Habit entity row and its schedule Version (ticket 24; CONTEXT.md
"Habit"). Completions, Pauses and the read-side folds live in
`core.habit_log`, split out purely to keep this file under this
project's ~300-line convention -- the seam is "configuration" vs. "log
and folds", not an ownership boundary of any kind.

Nothing here stores a streak, a shield count or an outcome (LVTM-0006).
The single stored exception, `habit.best_streak` (LVTM-0027), is moved
from `core.habit_log`, not from this module -- `correct_schedule` below
delegates to it via `core.habit_log._apply_correction_best_streak`
because a schedule Correction re-folds history exactly the way a
Completion or Pause write does. The same function also re-prices XP and
queues a coaching-note regeneration via `core.repair_hooks
.on_correction_range` (tickets 26/30) -- safe to import at this module's
top scope since `core.repair_hooks` only defers `core.economy.level`
internally (see its own docstring).

⚠️ No wall-clock calls anywhere in this module -- every function that
needs "today" takes it as an explicit `today: date` parameter.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from collections.abc import Iterable
from datetime import date
from enum import Enum

from core.areas import validate_area_id
from core.periods import anchored_week_period
from core.repair_hooks import on_correction_range
from core.versions import next_day_boundary, next_period_boundary


class ScheduleKind(Enum):
    """A Habit's schedule is either a set of weekdays (daily = all seven)
    or a target count per anchored week. Switching between the two is
    refused, not versioned (LVTM-0024) -- the two count different
    periods, so a streak spanning both is not a number."""

    WEEKDAY_SET = "weekday_set"
    N_PER_WEEK = "n_per_week"


ARCHIVE_HINT = "archive and create a new Habit instead"


def normalize_weekdays(weekdays: Iterable[int]) -> str:
    values = sorted({int(w) for w in weekdays})
    if not values or any(w < 0 or w > 6 for w in values):
        raise ValueError("weekdays must be a non-empty set of ints 0-6 (Mon=0..Sun=6)")
    return ",".join(str(w) for w in values)


def parse_weekdays(text: str) -> frozenset[int]:
    return frozenset(int(w) for w in text.split(","))


# ---------------------------------------------------------------------------
# Habit row
# ---------------------------------------------------------------------------


def get_habit(conn: sqlite3.Connection, habit_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM habit WHERE id = ?", (habit_id,)).fetchone()


def get_habit_or_raise(conn: sqlite3.Connection, habit_id: int) -> sqlite3.Row:
    row = get_habit(conn, habit_id)
    if row is None:
        raise ValueError(f"Habit id={habit_id} does not exist")
    return row


def get_live_habit_or_raise(conn: sqlite3.Connection, habit_id: int) -> sqlite3.Row:
    """Like `get_habit_or_raise`, but additionally rejects a soft-deleted
    Habit -- for **write** paths only (`log_completion`, `add_pause`,
    `supersede_schedule`). Read paths must keep returning a soft-deleted
    row (LVTM-0002), so this check is deliberately not folded into
    `get_habit_or_raise` itself, which read paths also call."""
    row = get_habit_or_raise(conn, habit_id)
    if row["deleted_at"] is not None:
        raise ValueError(f"habit {habit_id} is soft-deleted -- cannot write against it")
    return row


def create_habit(
    conn: sqlite3.Connection,
    area_id: int,
    name: str,
    schedule_kind: ScheduleKind,
    start_date: date,
    *,
    weekdays: Iterable[int] | None = None,
    n_per_week: int | None = None,
) -> int:
    """Create a Habit and its first schedule Version, effective from
    `start_date` itself -- the very first version is an establishment,
    not a Supersede, so it does not go through the next-boundary
    arithmetic that later edits do."""
    name = name.strip()
    if not name:
        raise ValueError("Habit name must not be empty")
    validate_area_id(conn, area_id)

    anchor_date: str | None = None
    weekdays_text: str | None = None
    n_per_week_value: int | None = None

    if schedule_kind is ScheduleKind.WEEKDAY_SET:
        if weekdays is None:
            raise ValueError("a weekday_set Habit requires `weekdays`")
        weekdays_text = normalize_weekdays(weekdays)
    elif schedule_kind is ScheduleKind.N_PER_WEEK:
        if n_per_week is None or n_per_week < 1:
            raise ValueError("an n_per_week Habit requires a positive `n_per_week`")
        n_per_week_value = n_per_week
        anchor_date = start_date.isoformat()
    else:  # pragma: no cover - defensive, Enum exhausts the real cases
        raise ValueError(f"unknown schedule kind {schedule_kind!r}")

    cursor = conn.execute(
        "INSERT INTO habit (area_id, name, anchor_date, best_streak) VALUES (?, ?, ?, 0)",
        (area_id, name, anchor_date),
    )
    habit_id = cursor.lastrowid
    if habit_id is None:
        raise RuntimeError("INSERT into habit did not produce a row id")

    conn.execute(
        "INSERT INTO habit_schedule_version "
        "(habit_id, schedule_kind, weekdays, n_per_week, effective_from) "
        "VALUES (?, ?, ?, ?, ?)",
        (habit_id, schedule_kind.value, weekdays_text, n_per_week_value, start_date.isoformat()),
    )
    conn.commit()
    return habit_id


def delete_habit(conn: sqlite3.Connection, habit_id: int) -> None:
    """Soft-delete a Habit (LVTM-0002) -- the escape hatch every refused
    schedule-kind switch below points to. The Habit row has no
    `archived_from`: unlike an Allowance it has no "stays due before
    this date" distinction to preserve (ticket 24), so plain soft-delete
    is enough."""
    row = get_habit_or_raise(conn, habit_id)
    if row["deleted_at"] is not None:
        raise ValueError(f"habit {habit_id} is already deleted")
    conn.execute(
        "UPDATE habit SET deleted_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
        (habit_id,),
    )
    conn.commit()


# ---------------------------------------------------------------------------
# Schedule Version: Supersede and Correction
# ---------------------------------------------------------------------------


def schedule_versions_for(conn: sqlite3.Connection, habit_id: int) -> list[sqlite3.Row]:
    """Every schedule Version for this Habit, oldest first. Public (not
    a leading-underscore helper) because `core.habit_log`'s
    `period_outcomes_for` reads it too."""
    rows = conn.execute(
        "SELECT * FROM habit_schedule_version WHERE habit_id = ? ORDER BY effective_from, id",
        (habit_id,),
    ).fetchall()
    if not rows:
        raise ValueError(f"habit {habit_id} has no schedule version")
    return rows


def _latest_schedule_version(conn: sqlite3.Connection, habit_id: int) -> sqlite3.Row:
    return schedule_versions_for(conn, habit_id)[-1]


def supersede_schedule(
    conn: sqlite3.Connection,
    habit_id: int,
    today: date,
    *,
    weekdays: Iterable[int] | None = None,
    n_per_week: int | None = None,
) -> None:
    """Append a new schedule Version -- the ordinary edit, and the
    default (LVTM-0025). Refuses a switch between schedule kinds
    (LVTM-0024): pass only the argument matching the Habit's current
    kind.

    Lands at the next legal boundary per LVTM-0024's table: the next day
    for a weekday set (each scheduled day is its own period), the next
    anchored-week boundary for an n_per_week count (an indivisible
    field -- the new target starts the next period whole, with nothing
    to blend)."""
    get_live_habit_or_raise(conn, habit_id)
    current = _latest_schedule_version(conn, habit_id)
    current_kind = ScheduleKind(current["schedule_kind"])

    if current_kind is ScheduleKind.WEEKDAY_SET:
        if weekdays is None or n_per_week is not None:
            raise ValueError(
                "supersede_schedule on a weekday_set Habit accepts only "
                f"`weekdays` -- switching to n_per_week is refused; {ARCHIVE_HINT}"
            )
        effective_from = next_day_boundary(today)
        conn.execute(
            "INSERT INTO habit_schedule_version "
            "(habit_id, schedule_kind, weekdays, n_per_week, effective_from) "
            "VALUES (?, 'weekday_set', ?, NULL, ?)",
            (habit_id, normalize_weekdays(weekdays), effective_from.isoformat()),
        )
    else:
        if n_per_week is None or weekdays is not None:
            raise ValueError(
                "supersede_schedule on an n_per_week Habit accepts only "
                f"`n_per_week` -- switching to weekday_set is refused; {ARCHIVE_HINT}"
            )
        if n_per_week < 1:
            raise ValueError("n_per_week must be a positive integer")
        habit_row = get_habit_or_raise(conn, habit_id)
        anchor = date.fromisoformat(habit_row["anchor_date"])
        current_period = anchored_week_period(today, anchor)
        effective_from = next_period_boundary(current_period)
        conn.execute(
            "INSERT INTO habit_schedule_version "
            "(habit_id, schedule_kind, weekdays, n_per_week, effective_from) "
            "VALUES (?, 'n_per_week', NULL, ?, ?)",
            (habit_id, n_per_week, effective_from.isoformat()),
        )
    conn.commit()


def correct_schedule(
    conn: sqlite3.Connection,
    habit_id: int,
    version_id: int,
    today: date,
    *,
    weekdays: Iterable[int] | None = None,
    n_per_week: int | None = None,
) -> None:
    """Edit a schedule Version **in place** -- the Habit's Correction
    (LVTM-0025): asserting the recorded schedule was never true, not
    merely retuning it going forward. History re-folds and
    `best_streak` may FALL. Refuses a schedule-kind switch exactly as
    `supersede_schedule` does -- a Correction can fix a miscounted
    target, never turn a weekday-set Habit into an n_per_week one.

    Also re-prices XP (`core.repair_hooks.on_correction_range`) and
    queues a coaching-note regeneration for every CLOSED month the
    corrected Version's own coverage window touches -- `[version
    .effective_from, next version's effective_from, or `today`)` -- never
    the Habit's whole history, since only that one Version's window
    actually re-folds."""
    # Imported here, not at module scope, to avoid a cross-module import
    # cycle: core.habit_log imports this module for schedule lookups.
    from core.habit_log import _apply_correction_best_streak

    versions = schedule_versions_for(conn, habit_id)
    version = next((v for v in versions if v["id"] == version_id), None)
    if version is None:
        raise ValueError(f"schedule version id={version_id} not found for habit {habit_id}")
    kind = ScheduleKind(version["schedule_kind"])

    if kind is ScheduleKind.WEEKDAY_SET:
        if weekdays is None or n_per_week is not None:
            raise ValueError(
                "correcting a weekday_set version accepts only `weekdays` -- "
                f"switching schedule kind is refused even via Correction; {ARCHIVE_HINT}"
            )
        conn.execute(
            "UPDATE habit_schedule_version SET weekdays = ? WHERE id = ?",
            (normalize_weekdays(weekdays), version_id),
        )
    else:
        if n_per_week is None or weekdays is not None:
            raise ValueError(
                "correcting an n_per_week version accepts only `n_per_week` -- "
                f"switching schedule kind is refused even via Correction; {ARCHIVE_HINT}"
            )
        if n_per_week < 1:
            raise ValueError("n_per_week must be a positive integer")
        conn.execute(
            "UPDATE habit_schedule_version SET n_per_week = ? WHERE id = ?",
            (n_per_week, version_id),
        )
    conn.commit()
    _apply_correction_best_streak(conn, habit_id, today)

    version_index = next(i for i, v in enumerate(versions) if v["id"] == version_id)
    window_start = date.fromisoformat(version["effective_from"])
    window_end = (
        date.fromisoformat(versions[version_index + 1]["effective_from"])
        if version_index + 1 < len(versions)
        else today
    )
    on_correction_range(conn, today, window_start, window_end)


@dataclass(frozen=True)
class WeekAnchorNotice:
    """What an about-to-be-created n-per-week Habit's week will look like,
    and whether it will match the ones already there (ticket 116).

    ⚠️ Informational, never a refusal. An anchor on any weekday is legal
    and often what someone wants; the defect was that the choice was
    being made silently by the calendar on the day you happened to create
    the Habit, and `anchor_date` can never be changed afterwards."""

    resets_on: str
    """Weekday name the new Habit's week will reset on, e.g. `Monday`."""

    others_reset_on: str | None
    """The weekday every existing n-per-week Habit resets on, or `None`
    when there are none or they already disagree among themselves."""

    conflicting: tuple[str, ...]
    """Names of existing n-per-week Habits that reset on a different day."""

    @property
    def differs(self) -> bool:
        return bool(self.conflicting)


def week_anchor_notice(
    conn: sqlite3.Connection, schedule_kind: ScheduleKind, start_date: date
) -> WeekAnchorNotice | None:
    """`None` for anything but an n-per-week Habit — a weekday-set Habit
    has no week to anchor, and an Allowance's week is fixed and
    Sunday-start (LVTM-0008), so neither can drift.

    ⚠️ Exists because `anchor_date` is set once from `start_date` and is
    **permanent**: `create_habit` writes it and nothing edits it. So the
    week a Habit runs on is decided by which day you happened to create
    it, forever — and LVTM-0029 requires a creation prompt to name every
    permanent field in full. This one was not named."""
    if schedule_kind is not ScheduleKind.N_PER_WEEK:
        return None

    resets_on = start_date.strftime("%A")
    rows = conn.execute(
        """
        SELECT h.name, h.anchor_date FROM habit_live h
        JOIN habit_schedule_version v ON v.habit_id = h.id
        WHERE v.schedule_kind = 'n_per_week'
        GROUP BY h.id
        ORDER BY h.id
        """
    ).fetchall()

    existing = {
        str(r["name"]): date.fromisoformat(r["anchor_date"]).strftime("%A") for r in rows
    }
    conflicting = tuple(name for name, day in existing.items() if day != resets_on)
    distinct = set(existing.values())
    return WeekAnchorNotice(
        resets_on=resets_on,
        others_reset_on=next(iter(distinct)) if len(distinct) == 1 else None,
        conflicting=conflicting,
    )
