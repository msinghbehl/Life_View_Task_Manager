"""The impact each system line shows (ticket 173 D2). A merge names everything
it re-files; an XP rate names every entity it re-prices, because a rate is
global, and what the last 30 days would have earned at it.

⚠️ The 30-day figure back-dates the new rate on a second throwaway copy, never
on the dry run's copy: that copy goes on to apply the real row, dated
tomorrow, and later lines read it.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Callable, Mapping
from datetime import date, timedelta
from typing import Any

from core.areas import area_bearing_tables, get_area
from core.change_sets.impacts import Render
from core.change_sets.lines import LineKind
from core.economy.fold import growth
from core.economy.xp_rates import XpEvent, set_xp_rate, xp_rate_as_of
from core.items import Kind
from core.versions import next_day_boundary

Impact = Callable[[sqlite3.Connection, Any, date], Render]

XP_WINDOW_DAYS = 30

# What a row of each area-bearing table is called. `item` is counted by kind
# instead; a table missing here is still counted, under its own name.
_NOUNS: Mapping[str, str] = {
    "habit": "Habit", "allowance": "Allowance", "goal": "Goal", "program": "Program",
    "view_area": "View", "motivation": "Motivation line",
}

# Who an event's rate prices from tomorrow: (noun, count of them now).
_PRICED: Mapping[XpEvent, tuple[str, str]] = {
    XpEvent.HABIT_COMPLETION: ("Habit", "SELECT COUNT(*) FROM habit_live"),
    XpEvent.ALLOWANCE_PERIOD_MET: (
        "Allowance", "SELECT COUNT(*) FROM allowance_live WHERE archived_from IS NULL OR archived_from > :today",
    ),
    XpEvent.GOAL_ACHIEVED: ("dated Goal", "SELECT COUNT(*) FROM goal_live WHERE kind = 'dated'"),
    XpEvent.TASK_COMPLETED: (
        "dated Task",
        "SELECT COUNT(*) FROM item_live WHERE kind = 'Task' AND status = 'Open' AND due_date IS NOT NULL",
    ),
}


def _counted(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def _label(conn: sqlite3.Connection, area_id: int) -> str:
    area = get_area(conn, area_id)
    if area is None:
        raise ValueError(f"Area id={area_id} does not exist")
    return area["label"]


def refiled(conn: sqlite3.Connection, area_id: int) -> list[str]:
    """Every row a merge of `area_id` moves, counted per noun."""
    counts: list[str] = []
    for table, column in area_bearing_tables(conn):
        if table == "item":
            for kind in Kind:
                n = conn.execute(
                    f"SELECT COUNT(*) FROM item WHERE {column} = ? AND kind = ?", (area_id, kind.value),
                ).fetchone()[0]
                if n:
                    counts.append(_counted(n, kind.value))
            continue
        n = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {column} = ?", (area_id,)).fetchone()[0]
        if n:
            counts.append(_counted(n, _NOUNS[table]) if table in _NOUNS else f"{n} {table}")
    return counts


def _area_create(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    def render(copy: sqlite3.Connection, area_id: int | None) -> str:
        area = get_area(copy, area_id)
        return f'New Area "{area["label"]}": {area["description"]}.'
    return render


def _area_rename(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    before = _label(conn, p.area_id)

    def render(copy: sqlite3.Connection, _: int | None) -> str:
        after = _label(copy, p.area_id)
        if after == before:
            raise ValueError("this area_rename changes nothing")
        return f'Area "{before}" → "{after}".'
    return render


def _area_merge(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    source, into = _label(conn, p.area_id), _label(conn, p.into_area_id)
    counts = refiled(conn, p.area_id)
    files = f"re-files {', '.join(counts)} and their history" if counts else "re-files nothing"
    return lambda copy, _: f'Merges "{source}" into "{into}": {files}.'


def _window_growth_at(conn: sqlite3.Connection, event: XpEvent, xp: int, since: date, today: date) -> int:
    """The window's growth had `xp` been in force from `since`, on a copy."""
    hypothetical = sqlite3.connect(":memory:")
    hypothetical.row_factory = conn.row_factory
    try:
        conn.backup(hypothetical)
        set_xp_rate(hypothetical, event, xp, since)
        return growth(hypothetical, since, today, today)
    finally:
        hypothetical.close()


def _xp_rate_set(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    starts = next_day_boundary(today)
    old = xp_rate_as_of(conn, p.event, starts)
    if old == p.xp:
        raise ValueError(f"this xp_rate_set changes nothing: {p.event.value} is already {old} XP")
    since = today - timedelta(days=XP_WINDOW_DAYS - 1)
    delta = _window_growth_at(conn, p.event, p.xp, since, today) - growth(conn, since, today, today)
    noun, count_sql = _PRICED[p.event]
    count = conn.execute(count_sql, {"today": today.isoformat()}).fetchone()[0]
    text = (
        f"From {starts}: {p.event.value.replace('_', ' ')} {old} → {p.xp} XP. "
        f"Applies to every {noun} ({count} now), not one. "
        f"Last {XP_WINDOW_DAYS} days at the new rate: {delta:+d} XP."
    )
    return lambda copy, _: text


SYSTEM_IMPACTS: Mapping[LineKind, Impact] = {
    LineKind.AREA_CREATE: _area_create,
    LineKind.AREA_RENAME: _area_rename,
    LineKind.AREA_MERGE: _area_merge,
    LineKind.XP_RATE_SET: _xp_rate_set,
}
