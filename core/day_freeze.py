"""A whole day declared off (ticket 83).

Every Habit and Allowance is treated as paused for a frozen day: nothing
is due, nothing is forgone, and no streak breaks. ⚠️ **Anything logged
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
from datetime import date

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


def frozen_day_intervals(conn: sqlite3.Connection) -> list[tuple[date, date | None]]:
    """Every live freeze, shaped as the `(paused_from, paused_until)`
    intervals the pause machinery already speaks.

    ⚠️ This is the whole integration. A frozen day *is* a one-day pause
    covering every entity, so both pause loaders append these and every
    downstream fold — streaks, the economy, the heatmap, the six Mark
    states — inherits the behaviour with no further change. Nothing new
    had to learn what a freeze is, and `core.versions.any_pause_covers`
    (the single interval-overlap test both entity kinds already share)
    was not touched.
    """
    rows = conn.execute(
        "SELECT day FROM day_freeze WHERE voided_at IS NULL ORDER BY day"
    ).fetchall()
    return [(_parse(r["day"]), _parse(r["day"])) for r in rows]


def frozen_days(conn: sqlite3.Connection) -> list[date]:
    """Every live frozen day, oldest first — for display."""
    return [start for start, _ in frozen_day_intervals(conn)]


def freeze_reason(conn: sqlite3.Connection, day: date) -> str | None:
    row = conn.execute(
        "SELECT reason FROM day_freeze WHERE day = ? AND voided_at IS NULL",
        (day.isoformat(),),
    ).fetchone()
    return row["reason"] if row is not None else None
