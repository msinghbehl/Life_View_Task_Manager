"""The impacts of the lines that rewrite history (ticket 171 D3): what each
moves in closed periods, read before and after on the dry run's copy, the
same pattern as `core.change_sets.impacts`.

The coaching-note clause is read off the copy's regeneration queue, never
re-derived: a line names a month only when its writer queued one.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Callable, Hashable, Mapping
from datetime import date, timedelta
from typing import Any

from core import allowance_log, habit_log
from core.allowances import Direction, bound_versions_for, get_allowance_or_raise
from core.change_sets.impacts import Render, schedule_text
from core.change_sets.lines import LineKind
from core.goal_readings import current_value
from core.goals import get_goal_or_raise
from core.habits import ScheduleKind, parse_weekdays, schedule_versions_for
from core.period_outcomes import RawOutcome
from core.periods import weekday_period
from core.units import Unit
from core.versions import resolve_as_of

Impact = Callable[[sqlite3.Connection, Any, date], Render]


def _queued(conn: sqlite3.Connection) -> set[int]:
    return {r["id"] for r in conn.execute("SELECT id FROM coaching_note_regen_queue")}


def _coaching(copy: sqlite3.Connection, before: set[int], today: date) -> str:
    keys = sorted(
        r["period_key"] for r in copy.execute("SELECT id, period_key FROM coaching_note_regen_queue")
        if r["id"] not in before
    )
    months = [date.fromisoformat(f"{key}-01") for key in keys]
    names = [f"{m:%B}" if m.year == today.year else f"{m:%B %Y}" for m in months]
    if not names:
        return ""
    if len(names) == 1:
        return f"; re-folds {names[0]}'s coaching note"
    return f"; re-folds the {', '.join(names[:-1])} and {names[-1]} coaching notes"


def _best(before: int, after: int) -> str:
    return f"Best {before} unchanged" if before == after else f"Best {before} → {after}"


def _habit_day(verb: str) -> Impact:
    def impact(conn: sqlite3.Connection, p: Any, today: date) -> Render:
        streak = habit_log.current_streak(conn, p.habit_id, today)
        best = habit_log.best_streak(conn, p.habit_id, today)
        queued = _queued(conn)

        def render(copy: sqlite3.Connection, _: int | None) -> str:
            after = habit_log.current_streak(copy, p.habit_id, today)
            best_after = habit_log.best_streak(copy, p.habit_id, today)
            return (
                f"{p.completed_on:%a} {p.completed_on} {verb}: streak {streak} → {after}, "
                f"{_best(best, best_after)}{_coaching(copy, queued, today)}."
            )
        return render
    return impact


def _verdict(conn: sqlite3.Connection, allowance_id: int, day: date, today: date) -> str:
    """The closed period containing `day`, as the period-outcome fold judged it."""
    allowance = get_allowance_or_raise(conn, allowance_id)
    period = allowance_log.current_period(conn, allowance_id, day)
    if period.end >= today:
        return "still open"
    earlier = allowance_log.period_outcomes_for(conn, allowance_id, period.start)
    through = allowance_log.period_outcomes_for(conn, allowance_id, period.end + timedelta(days=1))
    if len(through) != len(earlier) + 1:
        return "no verdict"
    failed = "breached" if allowance["direction"] == Direction.CAP.value else "missed"
    return {RawOutcome.MET: "met", RawOutcome.PAUSED: "paused", RawOutcome.FAILED: failed}[through[-1]]


def _entry_text(
    conn: sqlite3.Connection, sign: str, entry: Mapping[str, Any], before: Mapping[int, str], today: date
) -> str:
    unit, day = Unit(entry["unit"]), date.fromisoformat(entry["occurred_on"])
    moves = []
    for allowance_id in entry["allowance_ids"]:
        allowance = get_allowance_or_raise(conn, allowance_id)
        was, now = before[allowance_id], _verdict(conn, allowance_id, day, today)
        moved = f"goes {was} → {now}" if was != now else f"stays {now}"
        moves.append(f'against "{allowance["name"]}": that {allowance["period"]} {moved}')
    return f"{sign}{unit.format(entry['amount'])} {unit.value} on {day} " + "; ".join(moves)


def _entry_backfill(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    before = {a: _verdict(conn, a, p.occurred_on, today) for a in p.allowance_ids}
    queued = _queued(conn)
    entry = {"unit": p.unit.value, "occurred_on": p.occurred_on.isoformat(), "amount": p.amount,
             "allowance_ids": list(dict.fromkeys(p.allowance_ids))}
    return lambda copy, _: f"{_entry_text(copy, '+', entry, before, today)}{_coaching(copy, queued, today)}."


def _entries_voided_with(conn: sqlite3.Connection, entry_id: int) -> list[dict[str, Any]]:
    """The live Entries `void_entry` takes down with `entry_id`: its log group, or itself."""
    rows = conn.execute(
        "SELECT e.* FROM entry e JOIN entry src ON src.id = ? WHERE e.voided_at IS NULL AND "
        "(e.id = src.id OR (src.log_group IS NOT NULL AND e.log_group = src.log_group)) ORDER BY e.id",
        (entry_id,),
    ).fetchall()
    return [
        {**dict(row), "allowance_ids": [r["allowance_id"] for r in conn.execute(
            "SELECT allowance_id FROM entry_allowance WHERE entry_id = ? ORDER BY allowance_id", (row["id"],)
        )]}
        for row in rows
    ]


def _entry_void(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    voided = _entries_voided_with(conn, p.entry_id)
    before = {
        e["id"]: {a: _verdict(conn, a, date.fromisoformat(e["occurred_on"]), today) for a in e["allowance_ids"]}
        for e in voided
    }
    queued = _queued(conn)

    def render(copy: sqlite3.Connection, _: int | None) -> str:
        texts = ".\n".join(_entry_text(copy, "−", e, before[e["id"]], today) for e in voided)
        return f"{texts}{_coaching(copy, queued, today)}."
    return render


def _reading_backfill(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    unit = Unit(get_goal_or_raise(conn, p.goal_id)["unit"])
    before = current_value(conn, p.goal_id, today=today)

    def render(copy: sqlite3.Connection, _: int | None) -> str:
        after = current_value(copy, p.goal_id, today=today)
        return (
            f"Reading {unit.format(p.amount)} on {p.occurred_on}: "
            f"current {unit.format(before)} → {unit.format(after)}."
        )
    return render


def _habit_outcomes(conn: sqlite3.Connection, habit_id: int, today: date) -> dict[Hashable, RawOutcome]:
    """Each closed period's outcome keyed by the period: its day for a
    weekday-set Habit (a Correction can change which days were due), its
    position for an n-per-week one (its weeks never move)."""
    outcomes = habit_log.period_outcomes_for(conn, habit_id, today)
    versions = schedule_versions_for(conn, habit_id)
    if versions[0]["schedule_kind"] != ScheduleKind.WEEKDAY_SET.value:
        return dict(enumerate(outcomes))
    day, due = date.fromisoformat(versions[0]["effective_from"]), []
    while day < today:
        if weekday_period(day, parse_weekdays(resolve_as_of(versions, day)["weekdays"])) is not None:
            due.append(day)
        day += timedelta(days=1)
    if len(due) != len(outcomes):
        raise RuntimeError(f"habit {habit_id}: {len(due)} due days but {len(outcomes)} outcomes")
    return dict(zip(due, outcomes, strict=True))


def _changed(before: Mapping[Hashable, RawOutcome], after: Mapping[Hashable, RawOutcome]) -> str:
    n = sum(1 for key in before.keys() | after.keys() if before.get(key) != after.get(key))
    return f"{n} closed period{'' if n == 1 else 's'} change{'s' if n == 1 else ''} outcome"


def _correction(
    what: str, value: Callable[[sqlite3.Connection, Any], tuple[str, str]],
    outcomes: Callable[[sqlite3.Connection, int, date], Mapping[Hashable, RawOutcome]],
    best: Callable[[sqlite3.Connection, int, date], int], entity: str,
) -> Impact:
    def impact(conn: sqlite3.Connection, p: Any, today: date) -> Render:
        entity_id = getattr(p, entity)
        was, starts = value(conn, p)
        periods, best_before, queued = outcomes(conn, entity_id, today), best(conn, entity_id, today), _queued(conn)

        def render(copy: sqlite3.Connection, _: int | None) -> str:
            now, _ = value(copy, p)
            return (
                f"Corrects the {what} from {starts} as never true: {was} → {now}; "
                f"{_changed(periods, outcomes(copy, entity_id, today))}; "
                f"{_best(best_before, best(copy, entity_id, today))}{_coaching(copy, queued, today)}."
            )
        return render
    return impact


def _version(rows: list[sqlite3.Row], version_id: int) -> sqlite3.Row:
    version = next((v for v in rows if v["id"] == version_id), None)
    if version is None:
        raise ValueError(f"version id={version_id} is not one of this entity's versions")
    return version


def _schedule_value(conn: sqlite3.Connection, p: Any) -> tuple[str, str]:
    version = _version(schedule_versions_for(conn, p.habit_id), p.version_id)
    return schedule_text(version), version["effective_from"]


def _bound_value(conn: sqlite3.Connection, p: Any) -> tuple[str, str]:
    unit = Unit(get_allowance_or_raise(conn, p.allowance_id)["unit"])
    version = _version(bound_versions_for(conn, p.allowance_id), p.version_id)
    return unit.format(version["amount"]), version["effective_from"]


def _allowance_outcomes(conn: sqlite3.Connection, allowance_id: int, today: date) -> dict[Hashable, RawOutcome]:
    return dict(enumerate(allowance_log.period_outcomes_for(conn, allowance_id, today)))


HISTORY_IMPACTS: Mapping[LineKind, Impact] = {
    LineKind.HABIT_BACKFILL: _habit_day("marked done"),
    LineKind.HABIT_VOID: _habit_day("no longer done"),
    LineKind.ENTRY_BACKFILL: _entry_backfill,
    LineKind.ENTRY_VOID: _entry_void,
    LineKind.READING_BACKFILL: _reading_backfill,
    LineKind.HABIT_CORRECT: _correction(
        "schedule", _schedule_value, _habit_outcomes, habit_log.best_streak, "habit_id"),
    LineKind.ALLOWANCE_CORRECT: _correction(
        "bound", _bound_value, _allowance_outcomes, allowance_log.best_streak, "allowance_id"),
}
