"""A standing rest day — "Saturdays don't count" (ticket 103).

> *"I want saturday's to be a rest day or chill day where I won't get
> penalised for not completing my tasks or habits or allowances ... I
> still want to see if I can do some of the things this day and earn
> experience from it."*

Both halves of that already had an answer in the domain; neither had a
standing, recurring one.

⚠️ **The reward half needed no code at all.** LVTM-0024's "met wins over
paused" already decides a met period is MET even when a pause covers it,
so anything done on a rest day earns exactly as it always did. Measured:

    FROZEN day, NOT done     -> paused, earned  0, forgone 0, no break
    FROZEN day, done anyway  -> met,    earned 10, forgone 0, no break

⚠️ **The penalty half is where a rest day parts company with a freeze,
and it is not a small difference.** `any_pause_covers` asks whether any
pause *overlaps* the period, so one frozen day pauses the whole period
containing it:

    3-per-week Habit, 0 of 3 done, one Saturday frozen -> paused

Fine for a one-off. Applied every Saturday it is ruinous — every week
contains a Saturday, so every n-per-week Habit and every weekly/monthly
Allowance would be permanently excused and could never be owed again.

So a rest day excuses **only a period that IS that day**. A week that
merely contains a rest day still owes its three gym sessions; you do them
on the other six days. *A rest day removes that DAY's obligation, never
that WEEK's.*

⚠️ **Versioned**, because `mark(day) = satisfied / required` reads it
(LVTM-0024). Rows are appended with a new `effective_from` and resolved
as-of-the-date; changing the rule never rewrites a past Saturday.
"""
from __future__ import annotations

import sqlite3
from datetime import UTC, date, datetime

from core.periods import Period
from core.sources import Source
from core.versions import resolve_as_of

#: Monday=0 .. Sunday=6, matching `date.weekday()` and the `weekday_set`
#: Habit schedule, so the two never need translating between each other.
MONDAY, SATURDAY, SUNDAY = 0, 5, 6


def _serialize(weekdays: frozenset[int] | set[int] | list[int]) -> str:
    return ",".join(str(d) for d in sorted(set(weekdays)))


def _deserialize(raw: str) -> frozenset[int]:
    if not raw.strip():
        return frozenset()
    return frozenset(int(part) for part in raw.split(","))


def set_rest_days(
    conn: sqlite3.Connection,
    weekdays: frozenset[int] | set[int] | list[int],
    effective_from: date,
    *,
    source: Source,
) -> int:
    """Append a new rest-day Version, in force from `effective_from`.

    ⚠️ Appends, never updates. The fold reads this, so overwriting would
    silently re-judge every past Saturday under today's rule — the exact
    retroactive erasure LVTM-0024 exists to rule out.

    ⚠️ An EMPTY set is meaningful and is how you turn the rule off: it
    records "from here on, no rest days" while leaving every earlier
    Saturday excused, which is what actually happened."""
    for day in weekdays:
        if not MONDAY <= day <= SUNDAY:
            raise ValueError(
                f"weekday {day} is out of range -- Monday=0 .. Sunday=6, "
                "matching date.weekday() and the weekday_set schedule"
            )
    cursor = conn.execute(
        "INSERT INTO rest_day_rule (weekdays, effective_from, created_at, source) "
        "VALUES (?, ?, ?, ?)",
        (
            _serialize(weekdays),
            effective_from.isoformat(),
            datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            source.value,
        ),
    )
    conn.commit()
    rule_id = cursor.lastrowid
    if rule_id is None:  # pragma: no cover - defensive
        raise RuntimeError("INSERT into rest_day_rule did not produce a row id")
    return rule_id


def rest_day_versions(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """⚠️ `ORDER BY effective_from, id` is load-bearing: it is what makes
    `resolve_as_of`'s "last supplied wins" tiebreak mean "most recently
    written" when two rules land on the same boundary."""
    return conn.execute(
        "SELECT * FROM rest_day_rule ORDER BY effective_from, id"
    ).fetchall()


def rest_weekdays_on(conn: sqlite3.Connection, day: date) -> frozenset[int]:
    """The rest-day set in force on `day` — empty when no rule had taken
    effect yet, which is every database before this feature is used."""
    versions = rest_day_versions(conn)
    if not versions or day < date.fromisoformat(versions[0]["effective_from"]):
        return frozenset()
    return _deserialize(resolve_as_of(versions, day)["weekdays"])


def period_is_rest(period: Period, rest_weekdays: frozenset[int]) -> bool:
    """Whether this period is excused by a rest day.

    ⚠️ **Single-day periods only**, and this one line is the whole
    distinction from a freeze. A multi-day period that merely *contains*
    a rest day is NOT excused — otherwise a standing Saturday rule would
    permanently excuse every week and every month, since each contains
    one."""
    if not rest_weekdays:
        return False
    return period.start == period.end and period.start.weekday() in rest_weekdays
