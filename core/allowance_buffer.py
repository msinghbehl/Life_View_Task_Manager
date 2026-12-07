"""An Allowance's buffer Version side-table (ticket 69; LVTM-0024;
migration `0035_allowance_buffer.sql`) -- the honest fix for calories
that are systematically never logged (cooking oil, sauce, cream in
coffee...). Mirrors `core/allowances.py`'s bound Version and
`core/task_due_dates.py`'s due-date Version exactly, since all three are
the same shape: one dated configuration row, read **as-of-the-date,
never as-of-now**, via `core.versions.resolve_as_of`.

⚠️ **The buffer COUNTS toward the verdict** (ticket 69's own decision,
shape C): `logged + buffer <= bound` for a `cap` Allowance, so an
invisible 150 calories of cooking fat can genuinely turn a MET day into
a FAILED one. That is why this is a version side-table and not a plain
column -- `core.allowance_log.period_outcomes_for`'s `met` computation
reads it, so LVTM-0024's test applies in full.

⚠️ **`cap`-only, refused outright for a `floor`.** A buffer on a Floor
would mean "credit me protein I did not log", which pays you for not
logging (09 D8's honest-logging argument) -- `_refuse_floor` below is
the one choke point both write functions call, so there is no path that
leaves a `floor` Allowance with a buffer row.

⚠️ **One genuine difference from `allowance_bound_version`, driving most
of this module's shape:** a bound Version always exists from the
Allowance's own creation (`create_allowance` inserts the first one).
A buffer Version usually does NOT -- most Allowances never get one, and
even Calories itself has none until this ticket's own CLI call
establishes one, often well after the Allowance already has history.
`buffer_version_pairs` below is what makes every period before that
first establishment read as buffer 0 rather than raising out of
`resolve_as_of` -- a synthetic `(date.min, 0)` baseline is always
prepended, so "no buffer version at all" and "not yet established as of
this date" both resolve to 0 by construction, which is also what makes
"an Allowance with no buffer version folds exactly as before" true
without a special case threaded through every reader.

⚠️ No wall-clock calls anywhere in this module -- every function that
needs "today" takes it as an explicit `today` parameter.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.allowances import Direction, get_live_allowance_or_raise
from core.versions import next_day_boundary, resolve_as_of

# Always earlier than any real `effective_from` a live Allowance could
# carry -- the synthetic "no buffer yet" baseline `buffer_version_pairs`
# prepends, so a day before an Allowance's first real buffer Version
# resolves to 0 instead of raising `ValueError` out of `resolve_as_of`.
_EPOCH = date.min

ESTABLISH_HINT = "already has a buffer version -- use supersede_buffer to change it"
SUPERSEDE_HINT = "has no buffer version yet -- use establish_buffer for the first one"


def _refuse_floor(allowance: sqlite3.Row) -> None:
    """The one choke point both write functions below call -- ticket 69
    Q3. Raises regardless of whether a buffer was already set (there is
    no path that could have set one on a `floor` Allowance in the first
    place, since `direction` is itself fixed at creation and never
    editable, LVTM-0024)."""
    if Direction(allowance["direction"]) is not Direction.CAP:
        raise ValueError(
            "a buffer may only be set on a cap Allowance -- crediting a floor "
            "for calories never logged pays you for not logging (ticket 69 Q3)"
        )


def _validate_buffer_amount(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"buffer amount must be int, got {type(value).__name__}")
    if value < 0:
        raise ValueError(f"buffer amount must not be negative (got {value})")
    return value


def buffer_versions_for(conn: sqlite3.Connection, allowance_id: int) -> list[sqlite3.Row]:
    """Every REAL buffer Version ever recorded for this Allowance, oldest
    first -- unlike `core.allowances.bound_versions_for`, this may
    legitimately be `[]` (most Allowances never get one). Does not
    include the synthetic zero baseline `buffer_version_pairs` adds;
    callers that need "what applies as of this date" should use
    `resolve_buffer_as_of` or `buffer_version_pairs` instead."""
    return conn.execute(
        "SELECT * FROM allowance_buffer_version WHERE allowance_id = ? "
        "ORDER BY effective_from, id",
        (allowance_id,),
    ).fetchall()


def buffer_version_pairs(conn: sqlite3.Connection, allowance_id: int) -> list[tuple[date, int]]:
    """`(effective_from, buffer)` pairs for this Allowance, PLUS a
    synthetic `(date.min, 0)` baseline -- the input both
    `resolve_buffer_as_of` and `core.allowance_log.period_outcomes_for`'s
    blend (`core.versions.blended_value_for_period`) need, so there is
    always at least one candidate row and "never configured" reads as
    buffer 0 rather than raising. See this module's docstring."""
    rows = buffer_versions_for(conn, allowance_id)
    return [(_EPOCH, 0)] + [
        (date.fromisoformat(r["effective_from"]), int(r["buffer"])) for r in rows
    ]


def resolve_buffer_as_of(conn: sqlite3.Connection, allowance_id: int, as_of: date) -> int:
    """The buffer in force on `as_of` -- 0 if none has ever been recorded,
    or none yet qualifies as of this date. Never raises: the synthetic
    baseline in `buffer_version_pairs` guarantees a candidate for any
    `as_of`, however early."""
    pairs = buffer_version_pairs(conn, allowance_id)
    rows = [{"effective_from": ef, "buffer": b} for ef, b in pairs]
    version = resolve_as_of(rows, as_of)
    return int(version["buffer"])


def establish_buffer(
    conn: sqlite3.Connection, allowance_id: int, buffer_amount: int, effective_from: date
) -> None:
    """The first-ever buffer Version for an Allowance -- an establishment
    (LVTM-0025), not a Supersede: lands at `effective_from` itself
    (ordinarily today, but the caller names it explicitly -- no wall-clock
    call here) because there is no previously-in-force value for a
    same-day change to erase, mirroring `core.allowances.create_allowance`'s
    own first bound Version.

    Refused for a `floor` Allowance (`_refuse_floor`) and refused if a
    buffer Version already exists -- call `supersede_buffer` instead,
    which lands at the next day boundary rather than silently overwriting
    an existing configuration's start date."""
    allowance = get_live_allowance_or_raise(conn, allowance_id)
    _refuse_floor(allowance)
    buffer_amount = _validate_buffer_amount(buffer_amount)
    if buffer_versions_for(conn, allowance_id):
        raise ValueError(f"allowance {allowance_id} {ESTABLISH_HINT}")
    conn.execute(
        "INSERT INTO allowance_buffer_version (allowance_id, buffer, effective_from) "
        "VALUES (?, ?, ?)",
        (allowance_id, buffer_amount, effective_from.isoformat()),
    )
    conn.commit()


def supersede_buffer(conn: sqlite3.Connection, allowance_id: int, new_buffer: int, today: date) -> None:
    """Append a new buffer Version -- the ordinary edit (LVTM-0025).
    Lands at the next DAY boundary, never today: tightening the buffer at
    3pm must not fire a Breach for what was already consumed under the
    old assumption (LVTM-0024), the identical rule
    `core.allowances.supersede_bound` already follows for the bound
    itself.

    Refused for a `floor` Allowance (`_refuse_floor`) and refused if no
    buffer Version exists yet -- call `establish_buffer` for the first
    one, which lands immediately rather than waiting a day for a buffer
    that was never there to protect."""
    allowance = get_live_allowance_or_raise(conn, allowance_id)
    _refuse_floor(allowance)
    new_buffer = _validate_buffer_amount(new_buffer)
    if not buffer_versions_for(conn, allowance_id):
        raise ValueError(f"allowance {allowance_id} {SUPERSEDE_HINT}")
    effective_from = next_day_boundary(today)
    conn.execute(
        "INSERT INTO allowance_buffer_version (allowance_id, buffer, effective_from) "
        "VALUES (?, ?, ?)",
        (allowance_id, new_buffer, effective_from.isoformat()),
    )
    conn.commit()
