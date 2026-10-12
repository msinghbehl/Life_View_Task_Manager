"""Which weekday a weekly Allowance period begins on (ticket 122).

LVTM-0008 fixed this at Sunday-start because an Allowance week
"reconciles against an external calendar". That reasoning stands; the
premise was wrong for this user, whose week is Monday-Sunday — so
Monday-start *is* matching their calendar.

⚠️ **Versioned, because the fold reads it.** LVTM-0024's test applied
exactly as it is to a bound or a schedule. Measured before building:
changing the constant gave two of three Allowances different CLOSED
verdicts, moving streaks, XP and the heatmap with them.

⚠️ **Sunday-weeks and Monday-weeks cannot tile across a seam.** The week
containing the day before a Monday-start regime begins would otherwise
overlap the first week of that regime. So the last old-regime period is
**clipped** to end the day before `effective_from`, leaving a remnant
shorter than seven days. A one-day period judged against a weekly bound
is meaningless, so the remnant is meant to be frozen, not scored —
`clipped_remnant` names it so a caller can find it rather than
discovering it as a bizarre verdict.

⚠️ **This module is the ONE place a weekly Allowance period is
computed.** `core.allowance_log`, `core.economy_allowance_units` and
`core.economy_explain` all call it. Three copies of a boundary rule is
how two surfaces come to disagree about which week it is.
"""
from __future__ import annotations

import sqlite3
from datetime import UTC, date, datetime, timedelta

from core.periods import Period
from core.sources import Source
from core.versions import resolve_as_of

#: `date.weekday()` numbering, shared with `rest_day_rule` and the
#: weekday_set schedule so the three never need translating.
MONDAY, SUNDAY = 0, 6

#: ⚠️ What every database was before migration 0037. An absent row means
#: this, rather than a synthetic row asserting a decision nobody made.
DEFAULT_WEEK_START = SUNDAY


def set_week_start(
    conn: sqlite3.Connection, weekday: int, effective_from: date, *, source: Source
) -> int:
    """Append a new week-start Version.

    ⚠️ Appends, never updates — overwriting would re-judge every closed
    week under today's boundary, which is the whole thing this table
    exists to prevent.

    ⚠️ `effective_from` SHOULD be the new regime's own weekday, or the
    first period of the new regime is itself clipped short. Not enforced:
    a deliberate mid-week switch is legal and merely produces one short
    period, which the caller must then freeze."""
    if not MONDAY <= weekday <= SUNDAY:
        raise ValueError(f"weekday {weekday} out of range -- Monday=0 .. Sunday=6")
    cursor = conn.execute(
        "INSERT INTO week_start_version (weekday, effective_from, created_at, source) "
        "VALUES (?, ?, ?, ?)",
        (
            weekday,
            effective_from.isoformat(),
            datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            source.value,
        ),
    )
    conn.commit()
    rid = cursor.lastrowid
    if rid is None:  # pragma: no cover - defensive
        raise RuntimeError("INSERT into week_start_version produced no row id")
    return int(rid)


def week_start_versions(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """⚠️ `ORDER BY effective_from, id` is load-bearing: it makes
    `resolve_as_of`'s last-supplied-wins tiebreak mean "most recently
    written" when two changes land on one boundary."""
    return conn.execute(
        "SELECT * FROM week_start_version ORDER BY effective_from, id"
    ).fetchall()


def week_start_on(conn: sqlite3.Connection, day: date) -> int:
    """The weekday weeks begin on, as of `day`."""
    versions = week_start_versions(conn)
    if not versions or day < date.fromisoformat(versions[0]["effective_from"]):
        return DEFAULT_WEEK_START
    return int(resolve_as_of(versions, day)["weekday"])


def _next_boundary_after(conn: sqlite3.Connection, day: date) -> date | None:
    """The first `effective_from` strictly after `day`, if any."""
    for v in week_start_versions(conn):
        eff = date.fromisoformat(v["effective_from"])
        if eff > day:
            return eff
    return None


def week_period_for(conn: sqlite3.Connection, day: date) -> Period:
    """The weekly period containing `day`, under the regime in force
    *on that day*, clipped so regimes tile without overlap.

    ⚠️ Clipping is what makes two different week-starts coexist. Without
    it the Sunday week containing the day before a Monday regime begins
    would run on into that regime, and two periods would claim the same
    days."""
    start_weekday = week_start_on(conn, day)
    offset = (day.weekday() - start_weekday) % 7
    start = day - timedelta(days=offset)
    end = start + timedelta(days=6)

    # Clip the START to the regime this day belongs to: a period may not
    # reach back before its own `effective_from`.
    versions = week_start_versions(conn)
    if versions and day >= date.fromisoformat(versions[0]["effective_from"]):
        own = resolve_as_of(versions, day)
        eff = date.fromisoformat(own["effective_from"])
        start = max(start, eff)

    # Clip the END to the day before the next regime begins.
    nxt = _next_boundary_after(conn, day)
    if nxt is not None:
        end = min(end, nxt - timedelta(days=1))

    return Period(start=start, end=end)


def clipped_remnant(conn: sqlite3.Connection, day: date) -> bool:
    """Whether `day` falls in a period shortened by a regime change.

    ⚠️ Such a period is **not** a week and must not be scored against a
    weekly bound: a single Sunday judged against "at most 2 per week"
    either passes meaninglessly or fails unfairly. The caller freezes it
    (CLAUDE.md: a period never holds two verdicts)."""
    p = week_period_for(conn, day)
    return (p.end - p.start).days < 6


def is_clipped(allowance: sqlite3.Row, period: Period) -> bool:
    """Whether this period was shortened by a week-start change
    (ticket 122) and so is not a judgeable period.

    ⚠️ WEEK only. A `day` period is always one day and a `month` period
    is legitimately 28-31, so neither can be told apart from a remnant
    by length."""
    from core.allowance_log import AllowancePeriod

    if AllowancePeriod(allowance["period"]) is not AllowancePeriod.WEEK:
        return False
    return (period.end - period.start).days < 6
