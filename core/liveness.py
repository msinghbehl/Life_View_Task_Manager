"""Soft-delete liveness check -- whether a commitment is in force on a
given day (ticket 35; LVTM-0002).

A commitment is **in force on day `d`** iff:
    deleted_at IS NULL   OR   pacific_date(deleted_at) > d

So the deletion day itself, and every day after, is **not in force**;
every day before is unchanged. A deletion is an archival with the boundary
set to the deletion day.

⚠️ `deleted_at` is written as `strftime('%Y-%m-%dT%H:%M:%fZ','now')` — an
**ISO-8601 UTC** timestamp. Period boundaries are Pacific (LVTM-0008), so
the timestamp MUST be converted before its date is compared. A naive
`deleted_at[:10]` prefix comparison is wrong in the common case: anything
deleted between 5pm and midnight Pacific lands on the following UTC date.
"""
from __future__ import annotations

import sqlite3
from datetime import UTC, date, datetime

from core.periods import PACIFIC

# The four base tables holding soft-deletable commitments. `table` is
# interpolated into SQL below, so it is validated against this set rather
# than trusted -- every current caller passes a literal, but a helper that
# formats an unchecked name into a query is one refactor away from being
# an injection point.
_VALID_TABLES = frozenset({"habit", "allowance", "goal", "item"})


def in_force_on(conn: sqlite3.Connection, table: str, entity_id: int, day: date) -> bool:
    """Whether a commitment identified by (table, entity_id) is in force on
    calendar day `day`.

    Args:
        conn: Database connection.
        table: Base table name — must be one of {"habit", "allowance", "goal", "item"}.
        entity_id: The id within that table.
        day: The calendar day to check.

    Returns:
        True if the entity is in force on `day` (either never deleted, or
        deleted after `day`); False otherwise.

    Raises:
        ValueError: if `table` is not one of the permitted values.
    """
    if table not in _VALID_TABLES:
        raise ValueError(f"table must be one of {_VALID_TABLES}, got {table!r}")

    # Check if deleted_at is NULL or if pacific_date(deleted_at) > day.
    row = conn.execute(
        f"""SELECT deleted_at FROM {table} WHERE id = ?""",
        (entity_id,),
    ).fetchone()

    if row is None:
        # Entity doesn't exist at all — treat as not in force.
        return False

    deleted_at_utc = row["deleted_at"]
    if deleted_at_utc is None:
        # Never deleted — in force forever.
        return True

    # Convert the UTC timestamp to its Pacific calendar date and compare.
    # `deleted_at` is an ISO-8601 UTC string like '2026-09-06T05:56:01.483Z'.
    dt = datetime.fromisoformat(deleted_at_utc.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        # ⚠️ Not reachable through any current write path -- every writer
        # uses strftime('...Z'). Pinned anyway because the failure is
        # silent and host-dependent: `.astimezone()` on a *naive* datetime
        # assumes the machine's local timezone, so a bare timestamp would
        # read correctly on this Pacific dev Mac and shift by a day on the
        # UTC VPS the stack documents as the real host. Assume UTC, which
        # is what every writer here actually means.
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(PACIFIC).date() > day
