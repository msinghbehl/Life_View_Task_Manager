"""Version-side-table helpers (LVTM-0024) and the pause-interval overlap
test shared between Habit and Allowance.

A Version is one dated configuration row, read **as-of-the-date, never
as-of-now** — the general form Habit's schedule and Allowance's bound
both use. Three things live here because both entities need them
identically:

1. **`resolve_as_of`** — which version is in force on a given date.
2. **Supersede boundary arithmetic** — where a new version legally lands:
   the next *day* for a divisible quantity, the next *period* for an
   indivisible count (LVTM-0024). Never today.
3. **The day-weighted blend** — so a period spanning a version change
   yields exactly one verdict, never two, matching the ticket's worked
   arithmetic (`2400 x (14/30) + 2100 x (16/30)`) exactly.

Plus `any_pause_covers`, the one interval-overlap test both `habit_pause`
and `allowance_pause` share, so the overlap math is written once even
though the two pause tables themselves stay separate (mirroring the
Shield pools' deliberate separation).

Every blended figure here is a `fractions.Fraction`, never a `float` —
consistent with `core.units`' ban on floats in amounts, extended to any
derived quantity this system treats as authoritative.
"""
from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta
from fractions import Fraction
from typing import Protocol, TypeVar

from core.periods import Period


class _IndexableByColumn(Protocol):
    """What `resolve_as_of` needs from a version row: subscript access by
    column name. Both `sqlite3.Row` and a plain `dict` satisfy this
    without either needing to be a `Mapping` (`sqlite3.Row` supports
    `__getitem__` but is not registered as one)."""

    def __getitem__(self, key: str) -> object: ...


VersionRowT = TypeVar("VersionRowT", bound=_IndexableByColumn)


def _as_date(value: object) -> date:
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value)
    raise TypeError(f"expected a date or ISO date string, got {type(value).__name__}")


def resolve_as_of(
    rows: Sequence[VersionRowT],
    as_of: date,
    *,
    effective_from_key: str = "effective_from",
) -> VersionRowT:
    """The version row in force on `as_of`: the one with the latest
    `effective_from` that is `<= as_of` (LVTM-0024's "as-of-the-date,
    never as-of-now").

    Works for any dated version row shape — a schedule row, a bound row —
    since it only ever reads one column off each row (`rows` may be
    `sqlite3.Row` objects or plain dicts). Raises `ValueError` if no row
    applies, which means the entity did not exist yet at `as_of`.

    ⚠️ **`rows` must arrive in ascending precedence order**, which every
    caller gets from its own `ORDER BY effective_from, id`. Two versions
    can genuinely share an `effective_from` — a plain `max()` returns the
    *first* maximal row, so on that tie the OLDEST edit won and the newest
    became permanently invisible to every fold. Two Supersedes on one day
    land on the identical `next_day_boundary(today)`, so this was reachable
    from ordinary use: retuning a Cap twice in an afternoon, snoozing a
    Task twice, or appending two `xp_rate` rows the same day would keep the
    superseded value and silently price against it forever. The tiebreak
    below is therefore load-bearing, not defensive: among rows sharing the
    latest applicable `effective_from`, the LAST one supplied wins.
    """
    candidates = [r for r in rows if _as_date(r[effective_from_key]) <= as_of]
    if not candidates:
        raise ValueError(f"no version in force as of {as_of}")
    # Sorting on (date, position) rather than date alone makes the
    # tiebreak explicit, instead of resting on `max`'s own first-wins
    # behaviour — which is what silently produced last-write-LOSES here.
    _, winner = max(
        enumerate(candidates),
        key=lambda pair: (_as_date(pair[1][effective_from_key]), pair[0]),
    )
    return winner


def next_day_boundary(today: date) -> date:
    """Where a Supersede of a divisible-quantity field lands: the day
    after `today`. Never today itself — tightening a Cap at 3pm must not
    fire a Breach for what was already consumed under the old bound
    (LVTM-0024)."""
    return today + timedelta(days=1)


def next_period_boundary(current_period: Period) -> date:
    """Where a Supersede of an indivisible-count field lands: the first
    day of the period *after* `current_period`. Used for fields that
    count rather than measure — an N-per-week Habit's target count is the
    only one in this system — where there is nothing to blend, so the new
    value simply starts the next period whole (LVTM-0024)."""
    return current_period.end + timedelta(days=1)


def blend(segments: Sequence[tuple[int, int]]) -> Fraction:
    """The day-weighted blend of `(value, days)` segments, as an exact
    `Fraction` — never a `float`.

    `segments` need not be pre-sorted or de-duplicated; every segment
    contributes `value * days` to the total, divided by the sum of all
    `days`. Raises `ValueError` if the segments cover zero or negative
    days, since a blend needs at least one day to weight.
    """
    total_days = sum(days for _, days in segments)
    if total_days <= 0:
        raise ValueError("segments must cover a positive number of days")
    weighted_total = sum(value * days for value, days in segments)
    return Fraction(weighted_total, total_days)


def segments_for_period(
    versions: Sequence[tuple[date, int]], period: Period
) -> list[tuple[int, int]]:
    """Split `period` into `(value, days)` segments, one per Version
    whose effective range overlaps it — the input `blend` needs.

    `versions` is a list of `(effective_from, value)` pairs; they need
    not be pre-sorted. Handles a period spanning any number of version
    changes (not just two), so this generalises past the ticket's
    worked two-version example.
    """
    if not versions:
        raise ValueError("no versions supplied to segment a period against")
    sorted_versions = sorted(versions, key=lambda v: v[0])

    segments: list[tuple[int, int]] = []
    cursor = period.start
    period_end_exclusive = period.end + timedelta(days=1)
    while cursor < period_end_exclusive:
        as_of_rows = [{"effective_from": ef, "value": v} for ef, v in sorted_versions]
        current = resolve_as_of(as_of_rows, cursor)
        current_value = current["value"]
        assert isinstance(current_value, int)

        next_change = period_end_exclusive
        for effective_from, _ in sorted_versions:
            if cursor < effective_from < next_change:
                next_change = effective_from

        days = (next_change - cursor).days
        segments.append((current_value, days))
        cursor = next_change

    return segments


def blended_value_for_period(
    versions: Sequence[tuple[date, int]], period: Period
) -> Fraction:
    """`blend(segments_for_period(versions, period))` in one call — the
    single effective bound a spanning period is judged against
    (LVTM-0024), so a period never yields two verdicts."""
    return blend(segments_for_period(versions, period))


def period_overlaps_pause(
    period: Period, paused_from: date, paused_until: date | None
) -> bool:
    """Whether a single pause interval touches any part of `period`.

    An open-ended interval (`paused_until is None`) is paused
    indefinitely, so it overlaps every period from `paused_from` onward
    (CONTEXT.md "Pause")."""
    return paused_from <= period.end and (paused_until is None or paused_until >= period.start)


def any_pause_covers(
    period: Period, pauses: Sequence[tuple[date, date | None]]
) -> bool:
    """Whether *any* live pause interval overlaps `period` — the single
    interval-overlap test both `core.habits` and `core.allowances` call,
    so two holidays (or an injury and a holiday) never need their overlap
    math written twice. A second interval never erases the first: this
    only ever asks "does at least one cover it", so multiple overlapping
    or nested pauses fold correctly with no special-casing."""
    return any(period_overlaps_pause(period, pf, pu) for pf, pu in pauses)
