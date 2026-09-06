"""Allowance entity row and bound Version (ticket 24; CONTEXT.md
"Allowance"). The Entry log lives in `core.entries`, and Pauses and the
read-side folds (`Remaining`, `Pace`, `Breach`, streak/shield) live in
`core.allowance_log` -- both split out purely to keep each file under
this project's ~300-line convention. Import `create_entry`/`void_entry`
from `core.entries` directly.

Nothing here stores `Remaining`, `Pace`, a streak or a shield count
(LVTM-0006). The single stored exception, `allowance.best_streak`
(LVTM-0027), is moved from `core.allowance_log`, not from this module --
`correct_bound` below delegates to it because a bound Correction re-folds
history exactly the way an Entry write does.

⚠️ No wall-clock calls anywhere in this module -- every function that
needs "today" takes it as an explicit `today` parameter.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from datetime import date
from enum import Enum

from core.areas import validate_area_id
from core.repair_hooks import on_correction_range
from core.units import Unit
from core.versions import next_day_boundary


class Direction(Enum):
    """Fixed at creation, never editable (LVTM-0024) -- Cap<->Floor
    changes what a period *is*."""

    CAP = "cap"
    FLOOR = "floor"


class AllowancePeriod(Enum):
    """Fixed at creation, never editable, for the same reason as
    Direction."""

    DAY = "day"
    WEEK = "week"
    MONTH = "month"


ARCHIVE_HINT = "archive this Allowance and create a new one instead"


# ---------------------------------------------------------------------------
# Allowance row
# ---------------------------------------------------------------------------


def get_allowance(conn: sqlite3.Connection, allowance_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM allowance WHERE id = ?", (allowance_id,)).fetchone()


def get_allowance_or_raise(conn: sqlite3.Connection, allowance_id: int) -> sqlite3.Row:
    row = get_allowance(conn, allowance_id)
    if row is None:
        raise ValueError(f"Allowance id={allowance_id} does not exist")
    return row


def get_live_allowance_or_raise(conn: sqlite3.Connection, allowance_id: int) -> sqlite3.Row:
    """Like `get_allowance_or_raise`, but additionally rejects a
    soft-deleted Allowance -- for **write** paths only (`create_entry`,
    `supersede_bound`, `core.allowance_log.add_pause`). Read paths must
    keep returning a soft-deleted row (LVTM-0002), so this check is
    deliberately not folded into `get_allowance_or_raise` itself, which
    read paths also call."""
    row = get_allowance_or_raise(conn, allowance_id)
    if row["deleted_at"] is not None:
        raise ValueError(f"allowance {allowance_id} is soft-deleted -- cannot write against it")
    return row


def create_allowance(
    conn: sqlite3.Connection,
    area_id: int,
    name: str,
    direction: Direction,
    period: AllowancePeriod,
    unit: Unit,
    bound_amount: int,
    start_date: date,
) -> int:
    """Create an Allowance and its first bound Version, effective from
    `start_date` itself -- an establishment, not a Supersede."""
    name = name.strip()
    if not name:
        raise ValueError("Allowance name must not be empty")
    if isinstance(bound_amount, bool) or not isinstance(bound_amount, int):
        raise TypeError(f"bound_amount must be int, got {type(bound_amount).__name__}")
    validate_area_id(conn, area_id)

    cursor = conn.execute(
        "INSERT INTO allowance (area_id, name, direction, period, unit, best_streak) "
        "VALUES (?, ?, ?, ?, ?, 0)",
        (area_id, name, direction.value, period.value, unit.value),
    )
    allowance_id = cursor.lastrowid
    if allowance_id is None:
        raise RuntimeError("INSERT into allowance did not produce a row id")

    conn.execute(
        "INSERT INTO allowance_bound_version (allowance_id, amount, effective_from) "
        "VALUES (?, ?, ?)",
        (allowance_id, bound_amount, start_date.isoformat()),
    )
    conn.commit()
    return allowance_id


def archive_allowance(conn: sqlite3.Connection, allowance_id: int, archived_from: date) -> None:
    """Set `archived_from` (CONTEXT.md "Archive") -- stops being due
    from that date, stays due before it. Also the escape hatch every
    refused edit below points to."""
    get_allowance_or_raise(conn, allowance_id)
    conn.execute(
        "UPDATE allowance SET archived_from = ? WHERE id = ?",
        (archived_from.isoformat(), allowance_id),
    )
    conn.commit()


def delete_allowance(conn: sqlite3.Connection, allowance_id: int) -> None:
    """Soft-delete (LVTM-0002) -- distinct from `archive_allowance`:
    archiving is a domain event with a date; deleting removes the row
    from view entirely, mirroring `core.items.delete_item`."""
    row = get_allowance_or_raise(conn, allowance_id)
    if row["deleted_at"] is not None:
        raise ValueError(f"allowance {allowance_id} is already deleted")
    conn.execute(
        "UPDATE allowance SET deleted_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
        (allowance_id,),
    )
    conn.commit()


def change_direction(conn: sqlite3.Connection, allowance_id: int, new_direction: Direction) -> None:
    """Always refused (LVTM-0024) -- direction is fixed at creation.
    Exists as an explicit, discoverable function (rather than simply
    having no such function at all) so the refusal is a clear,
    documented error rather than an `AttributeError` a caller has to
    puzzle out."""
    get_allowance_or_raise(conn, allowance_id)
    raise ValueError(
        f"Allowance direction cannot be changed (Cap <-> Floor) -- {ARCHIVE_HINT}"
    )


def change_period(conn: sqlite3.Connection, allowance_id: int, new_period: AllowancePeriod) -> None:
    """Always refused (LVTM-0024) -- period is fixed at creation. See
    `change_direction`'s docstring for why this exists as a function
    rather than an absence."""
    get_allowance_or_raise(conn, allowance_id)
    raise ValueError(
        f"Allowance period cannot be changed (day <-> week <-> month) -- {ARCHIVE_HINT}"
    )


# ---------------------------------------------------------------------------
# Bound Version: Supersede and Correction
# ---------------------------------------------------------------------------


def bound_versions_for(conn: sqlite3.Connection, allowance_id: int) -> list[sqlite3.Row]:
    """Every bound Version for this Allowance, oldest first. Public
    because `core.allowance_log`'s `period_outcomes_for` and `remaining`
    both read it."""
    rows = conn.execute(
        "SELECT * FROM allowance_bound_version WHERE allowance_id = ? "
        "ORDER BY effective_from, id",
        (allowance_id,),
    ).fetchall()
    if not rows:
        raise ValueError(f"allowance {allowance_id} has no bound version")
    return rows


def has_started_by(conn: sqlite3.Connection, allowance_id: int, day: date) -> bool:
    """Whether this Allowance's first bound Version is in force on `day`.

    ⚠️ The symmetric partner to `archived_from`, and it was missing. An
    Allowance created with a future `effective_from` -- a real case: a
    commitment set up on a Saturday to begin the following Monday -- has
    no bound in force yet, so `core.allowance_log.remaining` raises
    `ValueError: no version in force` out of `core.versions.resolve_as_of`.
    Nothing caught it, so `RemainingGauge` and the Allowance
    `StreakPanel` both returned a 500 and took the whole Today screen
    down with them, for every Area, until the start date arrived.

    "Not started yet" is not an error and not a breach -- it is simply
    not due, exactly as `archived_from` means "no longer due". Callers
    listing *currently-due* Allowances filter on both ends."""
    first = bound_versions_for(conn, allowance_id)[0]["effective_from"]
    return date.fromisoformat(first) <= day


def started_by(
    conn: sqlite3.Connection, allowance_ids: Sequence[int], day: date
) -> tuple[int, ...]:
    """`allowance_ids` narrowed to those actually in force on `day`.

    ⚠️ **Every write path must filter through this**, not just the read
    widgets `has_started_by` was added for. An Entry written against an
    unstarted Allowance commits, and only *then* does receipt-building
    call `remaining()` and raise -- so the row survives while `bot.py`'s
    poller swallows the exception and advances the offset: the user sees
    silence, and a phantom Entry counts against a bound that does not
    exist yet. Pass `occurred_on`, never `today` -- a backfilled Entry
    belongs to the day it happened."""
    return tuple(a for a in allowance_ids if has_started_by(conn, a, day))


def supersede_bound(conn: sqlite3.Connection, allowance_id: int, new_amount: int, today: date) -> None:
    """Append a new bound Version -- the ordinary edit (LVTM-0025).
    Lands at the next *day* boundary, never today: tightening a Cap at
    3pm must not fire a Breach for what was already consumed under the
    old bound (LVTM-0024)."""
    get_live_allowance_or_raise(conn, allowance_id)
    if isinstance(new_amount, bool) or not isinstance(new_amount, int):
        raise TypeError(f"new_amount must be int, got {type(new_amount).__name__}")
    effective_from = next_day_boundary(today)
    conn.execute(
        "INSERT INTO allowance_bound_version (allowance_id, amount, effective_from) "
        "VALUES (?, ?, ?)",
        (allowance_id, new_amount, effective_from.isoformat()),
    )
    conn.commit()


def correct_bound(
    conn: sqlite3.Connection, allowance_id: int, version_id: int, new_amount: int, today: date
) -> None:
    """Edit a bound Version **in place** -- the Allowance's Correction
    (LVTM-0025): asserting the recorded bound was never true. History
    re-folds and `best_streak` may FALL.

    Also re-prices XP and queues a coaching-note regeneration
    (`core.repair_hooks.on_correction_range`) for every CLOSED month the
    corrected Version's own coverage window touches -- `[version
    .effective_from, next version's effective_from, or `today`)` -- never
    the Allowance's whole history."""
    # Imported here, not at module scope, to avoid a cross-module import
    # cycle: core.allowance_log imports this module for bound lookups.
    from core.allowance_log import _apply_correction_best_streak

    if isinstance(new_amount, bool) or not isinstance(new_amount, int):
        raise TypeError(f"new_amount must be int, got {type(new_amount).__name__}")
    versions = bound_versions_for(conn, allowance_id)
    version = next((v for v in versions if v["id"] == version_id), None)
    if version is None:
        raise ValueError(f"bound version id={version_id} not found for allowance {allowance_id}")

    conn.execute(
        "UPDATE allowance_bound_version SET amount = ? WHERE id = ?",
        (new_amount, version_id),
    )
    conn.commit()
    _apply_correction_best_streak(conn, allowance_id, today)

    version_index = next(i for i, v in enumerate(versions) if v["id"] == version_id)
    window_start = date.fromisoformat(version["effective_from"])
    window_end = (
        date.fromisoformat(versions[version_index + 1]["effective_from"])
        if version_index + 1 < len(versions)
        else today
    )
    on_correction_range(conn, today, window_start, window_end)


def edit_allowance(
    conn: sqlite3.Connection, allowance_id: int, *, name: str | None = None, area_id: int | None = None
) -> None:
    """Edit Allowance name/area_id (D4: validation in core)."""
    get_live_allowance_or_raise(conn, allowance_id)
    if name is not None:
        if not (name := name.strip()):
            raise ValueError("Allowance name must not be empty")
    if area_id is not None:
        validate_area_id(conn, area_id)
    if name is not None:
        conn.execute("UPDATE allowance SET name = ? WHERE id = ?", (name, allowance_id))
    if area_id is not None:
        conn.execute("UPDATE allowance SET area_id = ? WHERE id = ?", (area_id, allowance_id))
    if name is not None or area_id is not None:
        conn.commit()


# ---------------------------------------------------------------------------
# Entry -- append-only, voidable, many-to-many with Allowances. The
# functions themselves live in `core.entries`, not here: this module
# cannot re-export them without creating a real circular import
# (`core.entries` needs `get_live_allowance_or_raise` from *this*
# module), so callers must import `create_entry`/`void_entry` from
# `core.entries` directly.
# ---------------------------------------------------------------------------
