"""Effort, counted rather than judged (ticket 105).

> *"Turn them into a positive signal ... reinforce to my mind that I am
> rewarding my effort not the final result, so that I find joy in doing
> these hard things."*

⚠️ **Every figure here counts ACTS, never verdicts.** That is the whole
discipline of the module. `satisfied ÷ required` is an outcome and falls
on a hard day; a count of things you did cannot fall because the day went
badly. The economy already has outcome measures and they live elsewhere
(`core.economy.heatmap`, `core.economy.fold`) — nothing here duplicates them.

⚠️ **The consistency curve has ONE owner, and it is not this module.**
When ticket 105 wrote these folds, LVTM-0030 was designed but
unimplemented, so the curve was reproduced here with a note saying it
must be deleted the moment `core.economy.price` took ownership. Ticket 59
then shipped it (`core.economy.price.consistency`,
`CONSISTENCY_RATE`), and this module now imports it rather than keeping
a second copy to drift against — exactly as that note instructed.

⚠️ The figure is therefore no longer merely decorative: XP genuinely
compounds with a streak now. The display wording stays "consistency"
rather than "worth" anyway, because this fold reads **current** streaks
across every Habit while `price` reads the streak *entered* for one
period — the two numbers are close but not the same, and claiming one is
the other would be a new false precision in place of the old one.

⚠️ **Nothing here is stored** (LVTM-0006). These are folds over the same
completion log the streaks and heatmap read, so a morning message can
never contradict the page it describes.

⚠️ No wall-clock calls — every function takes its dates explicitly, so a
past day can be described exactly as the live one is (ticket 104).
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction

from core.economy.price import consistency as economy_consistency

def consistency_of(streak: int) -> Fraction:
    """`min(1.01^streak, 2)` -- LVTM-0030's curve, reaching the cap at 70.

    ⚠️ Delegates to `core.economy.price.consistency`, the ONE owner, so
    this module cannot drift from the curve the economy actually prices
    with. It was a local copy only while LVTM-0030 was unimplemented, and
    that copy's own note said to delete it the day ownership moved — which
    ticket 59 did."""
    return economy_consistency(streak)


@dataclass(frozen=True)
class ConsistencyMeasure:
    """How far consistency has compounded, across live Habits.

    `best_names` is capped by the caller; `average` is over Habits with a
    live streak only -- including every zero-streak Habit would make the
    figure a compliance rate in disguise, which is exactly the outcome
    measure this module refuses to produce."""

    average: Fraction
    best: Fraction
    best_names: tuple[str, ...]
    counted: int

    @property
    def average_percent(self) -> int:
        return round((float(self.average) - 1) * 100)

    @property
    def best_percent(self) -> int:
        return round((float(self.best) - 1) * 100)


def consistency_measure(conn: sqlite3.Connection, day: date) -> ConsistencyMeasure | None:
    """`None` when nothing has a streak yet -- day one of a database, and
    the honest answer is to say nothing rather than render `1.00×`."""
    from core.habit_log import current_streak

    scored: list[tuple[str, Fraction]] = []
    for row in conn.execute("SELECT id, name FROM habit_live ORDER BY id"):
        try:
            streak = current_streak(conn, int(row["id"]), day)
        except ValueError:
            continue  # not started yet -- no streak to measure
        if streak > 0:
            scored.append((str(row["name"]), consistency_of(streak)))
    if not scored:
        return None
    best = max(m for _, m in scored)
    return ConsistencyMeasure(
        average=sum((m for _, m in scored), Fraction(0)) / len(scored),
        best=best,
        best_names=tuple(n for n, m in scored if m == best),
        counted=len(scored),
    )


def first_logged_day(conn: sqlite3.Connection) -> date | None:
    row = conn.execute(
        "SELECT MIN(completed_on) d FROM habit_completion WHERE voided_at IS NULL"
    ).fetchone()
    return date.fromisoformat(row["d"]) if row and row["d"] else None


def completions_by_day(
    conn: sqlite3.Connection, since: date, until: date
) -> dict[date, int]:
    """Acts per day in `[since, until]`. Days with none are absent, not
    zero -- the caller decides whether a gap is a zero or outside range,
    and conflating those is how "you did nothing" gets said about a day
    before the system existed."""
    rows = conn.execute(
        """
        SELECT completed_on d, COUNT(*) n FROM habit_completion
        WHERE voided_at IS NULL AND completed_on BETWEEN ? AND ?
        GROUP BY completed_on
        """,
        (since.isoformat(), until.isoformat()),
    ).fetchall()
    return {date.fromisoformat(r["d"]): int(r["n"]) for r in rows}


def days_shown_up(conn: sqlite3.Connection, since: date, until: date) -> int:
    """⚠️ Deliberately returns a bare count and NO denominator. "Shown up
    21 days" is a record; "21 of 22" is an accusation the first time a
    day is missed, and the two are one `/` apart."""
    return len(completions_by_day(conn, since, until))


def total_completions(conn: sqlite3.Connection, since: date, until: date) -> int:
    return sum(completions_by_day(conn, since, until).values())


@dataclass(frozen=True)
class Throughput:
    """Acts per day, early window versus recent, and the change between.

    ⚠️ Compares RATES, not totals: a longer history would otherwise
    always look like improvement simply by having more days in it."""

    early_per_day: Fraction
    recent_per_day: Fraction
    window_days: int

    @property
    def percent_change(self) -> int | None:
        if self.early_per_day == 0:
            return None
        return round((float(self.recent_per_day / self.early_per_day) - 1) * 100)


def throughput_change(
    conn: sqlite3.Connection, day: date, window_days: int = 7
) -> Throughput | None:
    """`None` until there is enough history for two non-overlapping
    windows -- inventing a comparison out of four days would report a
    swing of hundreds of percent from noise."""
    first = first_logged_day(conn)
    if first is None or (day - first).days + 1 < window_days * 2:
        return None
    by_day = completions_by_day(conn, first, day)

    def rate(start: date, end: date) -> Fraction:
        days = (end - start).days + 1
        total = sum(n for d, n in by_day.items() if start <= d <= end)
        return Fraction(total, days)

    return Throughput(
        early_per_day=rate(first, first + timedelta(days=window_days - 1)),
        recent_per_day=rate(day - timedelta(days=window_days - 1), day),
        window_days=window_days,
    )


def best_day(conn: sqlite3.Connection, since: date, until: date) -> tuple[date, int] | None:
    by_day = completions_by_day(conn, since, until)
    if not by_day:
        return None
    return max(by_day.items(), key=lambda kv: (kv[1], kv[0]))


def comeback_days(conn: sqlite3.Connection, since: date, until: date, floor: int = 5) -> list[date]:
    """Days with real work that FOLLOW a day with none.

    ⚠️ The most valuable lens this module has, because it praises effort
    exactly where the outcome was bad the day before — which is the
    association the whole feature exists to build. It is also empty for
    anyone who has never missed a day, and callers must skip it rather
    than render nothing."""
    by_day = completions_by_day(conn, since, until)
    out: list[date] = []
    day = since + timedelta(days=1)
    while day <= until:
        if by_day.get(day, 0) >= floor and by_day.get(day - timedelta(days=1), 0) == 0:
            out.append(day)
        day += timedelta(days=1)
    return out
