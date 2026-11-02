"""Growth, Lost and Forgone **per month**, each broken down by Area
(ticket 124) -- `Growth`'s "Month by month" section.

Every figure here is one of `core.economy_fold`'s three windowed figures
read at a single month's window, so a month row can never disagree with
the page's own panels at that window (LVTM-0018: a different horizon is
a different `window`, never a different widget).

⚠️ **The per-Area cells are apportioned, not rounded one by one.** Each
cell rounding on its own drifts from the month's figure -- three Areas at
30.301 XP apiece round to 30 + 30 + 30 = 90 against a month of 91 -- and
a breakdown that does not add up to the figure it breaks down is one
nobody can trust (the promise `forgone-detail` already makes for its
rows). `apportion` hands the rounding remainder to the cells closest to
the next whole XP (largest remainder), so every cell stays within one XP
of its exact value *and* the cells sum to the month exactly.

⚠️ **No figure here is summed across months.** A total of every month
since launch is a lifetime total by another name, which LVTM-0012
forbids; each `MonthBreakdown` instead carries its own `since`/`until`.

⚠️ **One walk of the fold per call.** `_fold_everything` re-walks all of
history; calling `growth()` per month per Area would repeat that walk
dozens of times per page load. Events are bucketed by month once.

⚠️ Area is inherited live (LVTM-0026), exactly as in
`core.economy_area`: re-filing a Habit re-files its monthly history too.

⚠️ No wall-clock calls anywhere in this module.
"""
from __future__ import annotations

import math
import sqlite3
from collections import defaultdict
from collections.abc import Hashable, Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction
from typing import TypeVar

from core.economy_area import _area_id_for
from core.economy_events import PricedEvent
from core.economy_fold import _fold_everything, _validate_window
from core.economy_price import round_xp

K = TypeVar("K", bound=Hashable)

_EARNED, _BROKEN, _FORGONE = 0, 1, 2


@dataclass(frozen=True)
class AreaMonth:
    """One Area's three figures for one month. `lost_xp` is non-positive,
    matching `core.economy_fold.lost`."""

    area_id: int
    label: str
    growth_xp: int
    lost_xp: int
    forgone_xp: int


@dataclass(frozen=True)
class MonthBreakdown:
    """One calendar month's figures, clipped to the requested window.

    `partial` is True when `since`/`until` do not cover the whole month --
    the month still in progress, or the first month of a window that
    starts mid-month -- so the page can say *to date* / *since* instead
    of implying a full month that was not observed."""

    month: str
    since: date
    until: date
    partial: bool
    growth_xp: int
    lost_xp: int
    forgone_xp: int
    areas: tuple[AreaMonth, ...]


def apportion(parts: Mapping[K, Fraction]) -> dict[K, int]:
    """Round each exact part to an integer so the results sum to
    `round_xp` of the exact total (largest-remainder method).

    Every part is floored, then the shortfall is handed out one XP at a
    time to the parts with the largest fractional remainder, ties broken
    by key so the result never depends on dict order. Only a part with a
    non-zero remainder can receive one, so no cell ever moves a whole XP
    from its exact value."""
    total = round_xp(sum(parts.values(), Fraction(0)))
    result = {key: math.floor(value) for key, value in parts.items()}
    shortfall = total - sum(result.values())
    by_remainder = sorted(parts, key=lambda key: (-(parts[key] - result[key]), key))
    for key in by_remainder[:shortfall]:
        result[key] += 1
    return result


def _month_windows(since: date, until: date) -> list[tuple[str, date, date, bool]]:
    windows = []
    first = since.replace(day=1)
    while first <= until:
        next_first = (first + timedelta(days=32)).replace(day=1)
        last = next_first - timedelta(days=1)
        lo, hi = max(first, since), min(last, until)
        windows.append((first.strftime("%Y-%m"), lo, hi, (lo, hi) != (first, last)))
        first = next_first
    return windows


def _bucket(
    conn: sqlite3.Connection,
    lists: Iterable[tuple[int, Iterable[PricedEvent]]],
    since: date,
    until: date,
) -> dict[str, dict[int, list[Fraction]]]:
    """`{month: {area_id: [earned, broken, forgone]}}`, exact."""
    area_of: dict[tuple[object, int], int] = {}
    buckets: dict[str, dict[int, list[Fraction]]] = defaultdict(
        lambda: defaultdict(lambda: [Fraction(0)] * 3)
    )
    for slot, events in lists:
        for e in events:
            if not (since <= e.on <= until):
                continue
            key = (e.entity_kind, e.entity_id)
            if key not in area_of:
                area_of[key] = _area_id_for(conn, e.entity_kind, e.entity_id)
            buckets[e.on.strftime("%Y-%m")][area_of[key]][slot] += e.xp
    return buckets


def _areas_for(cells: Mapping[int, list[Fraction]], labels: Mapping[int, str]) -> tuple[AreaMonth, ...]:
    growth = apportion({a: v[_EARNED] - v[_BROKEN] for a, v in cells.items()})
    broken = apportion({a: v[_BROKEN] for a, v in cells.items()})
    forgone = apportion({a: v[_FORGONE] for a, v in cells.items()})
    rows = [
        AreaMonth(a, labels.get(a, ""), growth[a], -broken[a], forgone[a])
        for a, v in cells.items()
        if any(v)
    ]
    return tuple(sorted(rows, key=lambda r: (-r.growth_xp, r.area_id)))


def monthly_by_area(
    conn: sqlite3.Connection, since: date, until: date, today: date
) -> tuple[MonthBreakdown, ...]:
    """Every calendar month touching `[since, until]`, oldest first, each
    with its Growth/Lost/Forgone and the per-Area cells that sum to them.
    A month with no activity is present with zeros, not omitted -- a
    quiet month is a legitimate state, not a gap."""
    _validate_window(since, until, today)
    events = _fold_everything(conn, today)
    buckets = _bucket(
        conn,
        ((_EARNED, events.earned), (_BROKEN, events.breaks), (_FORGONE, events.forgone)),
        since,
        until,
    )
    labels = {r["id"]: r["label"] for r in conn.execute("SELECT id, label FROM area")}

    months = []
    for key, lo, hi, partial in _month_windows(since, until):
        cells = buckets.get(key, {})
        earned = sum((v[_EARNED] for v in cells.values()), Fraction(0))
        broken = sum((v[_BROKEN] for v in cells.values()), Fraction(0))
        forgone = sum((v[_FORGONE] for v in cells.values()), Fraction(0))
        months.append(
            MonthBreakdown(
                month=key,
                since=lo,
                until=hi,
                partial=partial,
                growth_xp=round_xp(earned - broken),
                lost_xp=-round_xp(broken),
                forgone_xp=round_xp(forgone),
                areas=_areas_for(cells, labels),
            )
        )
    return tuple(months)
