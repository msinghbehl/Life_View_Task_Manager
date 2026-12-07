"""The writers system lines call (ticket 173 D1), reached only through
`core.change_sets.apply.apply_line`. A new XP rate lands at the next day
boundary, like every other versioned price (LVTM-0013)."""
from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from datetime import date
from typing import Any

from core import areas
from core.change_sets.lines import LineKind
from core.change_sets.system_payloads import AreaCreate, AreaMerge, AreaRename, XpRateSet
from core.economy import xp_rates
from core.sources import Source
from core.versions import next_day_boundary


def _area_create(conn: sqlite3.Connection, p: AreaCreate, today: date, source: Source, line_id: int | None) -> int:
    return areas.create_area(conn, p.label, p.description)


def _area_rename(conn: sqlite3.Connection, p: AreaRename, today: date, source: Source, line_id: int | None) -> None:
    areas.rename_area(conn, p.area_id, p.label)


def _area_merge(conn: sqlite3.Connection, p: AreaMerge, today: date, source: Source, line_id: int | None) -> None:
    areas.retire_area(conn, p.area_id, reassign_to_id=p.into_area_id)


def _xp_rate_set(conn: sqlite3.Connection, p: XpRateSet, today: date, source: Source, line_id: int | None) -> None:
    if p.xp < 0:
        raise ValueError(f"xp must not be negative, got {p.xp}")
    xp_rates.set_xp_rate(conn, p.event, p.xp, next_day_boundary(today))


SYSTEM_WRITERS: Mapping[LineKind, Any] = {
    LineKind.AREA_CREATE: _area_create,
    LineKind.AREA_RENAME: _area_rename,
    LineKind.AREA_MERGE: _area_merge,
    LineKind.XP_RATE_SET: _xp_rate_set,
}
