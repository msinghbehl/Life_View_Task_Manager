"""A whole day declared off (ticket 83).

Every Habit and Allowance whose period IS that day is treated as paused:
nothing is due, nothing is forgone, and no streak breaks. ⚠️ A week or a
month is excused only when every one of its days is frozen (ticket 127);
one frozen day inside a week leaves the week owed, and a weekly
commitment is let off on its own, by pausing it. ⚠️ **Anything logged
anyway still earns** — that needed no change at all, because
[LVTM-0024](../docs/adr/0024-anything-the-closed-period-fold-reads-is-versioned.md)'s
"met wins over paused" already decides a met period is MET even when a
pause covers it. A freeze removes the *obligation*, never the *reward*.

⚠️ **A freeze is one stored row, not a pause per entity.** Written as 30
`habit_pause`/`allowance_pause` rows it would take 30 voids to undo and
would silently miss any Habit created afterwards. As a property of the
day, it covers whatever exists when the fold runs.

⚠️ **Storing it does not breach LVTM-0006.** "I took Thursday off" is a
declared fact — an *input* to the folds, like a completion or a pause —
never an output of one. Nothing derived from it is stored: the heatmap
states, streaks and XP all still fold fresh on every read.

⚠️ **Tasks are not covered, deliberately.** A dated Task's due date is
versioned, so "don't count today" and "move the deadline" are two
different acts, and
[LVTM-0025](../docs/adr/0025-a-correction-differs-a-backfill-completes.md)
forbids inferring one from the other. A Task due on a frozen day is still
due.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Callable
from datetime import date, timedelta

from core.periods import Period
from core.sources import Source


def _parse(day: str | date) -> date:
    return day if isinstance(day, date) else date.fromisoformat(day)


def freeze_day(
    conn: sqlite3.Connection,
    day: date,
    today: date,
    reason: str | None = None,
    *,
    source: Source,
) -> int:
    """Declare `day` off. Returns the new freeze's id.

    ⚠️ **Refuses a past day.** Freezing a day that has already closed
    would move a settled verdict — erasing a Forgone figure and repainting
    a heatmap Mark that the user has already seen. That is a Correction
    (LVTM-0025), a deliberately distinct act, and inferring it from an
    ordinary "freeze" would be exactly the conflation that ADR forbids.
    Today and any future day are fine: today's period has not closed, so
    nothing is being rewritten.

    ⚠️ **Refuses an already-frozen day** rather than inserting a second
    row. A duplicate would need two voids to undo, and answering "done"
    to a call that changed nothing is the false success CLAUDE.md rules
    out.
    """
    if day < today:
        raise ValueError(
            f"{day} has already closed -- freezing it would rewrite a settled "
            "verdict. Only today or a future day can be frozen."
        )
    if is_frozen(conn, day):
        raise ValueError(f"{day} is already frozen")

    cleaned = (reason or "").strip() or None
    cursor = conn.execute(
        "INSERT INTO day_freeze (day, reason, source) VALUES (?, ?, ?)",
        (day.isoformat(), cleaned, source.value),
    )
    conn.commit()
    return int(cursor.lastrowid)


def unfreeze_day(conn: sqlite3.Connection, day: date, today: date) -> None:
    """Void the live freeze on `day` (LVTM-0002 — the row stays).

    ⚠️ Refuses a past day for the same reason `freeze_day` does, and the
    symmetry matters: if un-freezing a closed day were allowed, a day
    could be frozen today and un-frozen next week, re-introducing the very
    retroactive verdict change the freeze path refuses head-on.
    """
    if day < today:
        raise ValueError(
            f"{day} has already closed -- un-freezing it would rewrite a settled "
            "verdict. Only today or a future day can be un-frozen."
        )
    if not is_frozen(conn, day):
        raise ValueError(f"{day} is not frozen")

    conn.execute(
        "UPDATE day_freeze SET voided_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') "
        "WHERE day = ? AND voided_at IS NULL",
        (day.isoformat(),),
    )
    conn.commit()


def is_frozen(conn: sqlite3.Connection, day: date) -> bool:
    row = conn.execute(
        "SELECT 1 FROM day_freeze WHERE day = ? AND voided_at IS NULL",
        (day.isoformat(),),
    ).fetchone()
    return row is not None


def frozen_period_intervals(
    conn: sqlite3.Connection, period_of: Callable[[date], Period]
) -> list[tuple[date, date | None]]:
    """Every period this entity's `period_of` puts a frozen day in, kept
    only when **every** day of that period is frozen -- shaped as the
    `(paused_from, paused_until)` intervals the pause machinery speaks.

    ⚠️ Ticket 127. This used to return every frozen day as a one-day
    interval, and `core.versions.any_pause_covers` tests OVERLAP, so one
    frozen Thursday excused every n-per-week Habit's whole week and every
    monthly Allowance's whole month. A freeze now follows ticket 103's
    rest-day rule: it removes a DAY's obligation, never a WEEK's. For a
    daily period the day *is* the period, so nothing changed there; a
    week or month is excused only when all of it is frozen.

    ⚠️ Still the whole integration: both pause loaders append these, so
    the streak fold, the economy fold and the heatmap inherit the rule
    with no further change. `period_of` is the caller's because only the
    caller knows its period -- a Habit's week is anchored, an
    Allowance's is the versioned calendar week (ticket 122).
    """
    frozen = set(frozen_days(conn))
    seen: set[Period] = set()
    intervals: list[tuple[date, date | None]] = []
    for day in sorted(frozen):
        period = period_of(day)
        if period in seen:
            continue
        seen.add(period)
        if period_is_frozen(period, frozen):
            intervals.append((period.start, period.end))
    return intervals


def period_is_frozen(period: Period, frozen: set[date]) -> bool:
    """Whether every day of `period` is in `frozen`."""
    span = (period.end - period.start).days + 1
    return all(period.start + timedelta(days=i) in frozen for i in range(span))


def frozen_days(conn: sqlite3.Connection) -> list[date]:
    """Every live frozen day, oldest first."""
    rows = conn.execute(
        "SELECT day FROM day_freeze WHERE voided_at IS NULL ORDER BY day"
    ).fetchall()
    return [_parse(r["day"]) for r in rows]


def freeze_reason(conn: sqlite3.Connection, day: date) -> str | None:
    row = conn.execute(
        "SELECT reason FROM day_freeze WHERE day = ? AND voided_at IS NULL",
        (day.isoformat(),),
    ).fetchone()
    return row["reason"] if row is not None else None
