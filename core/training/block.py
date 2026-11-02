"""Training Block boundaries -- ticket 113's cadence half (LVTM-0033;
migration `0036_training_block.sql`).

A Block is the window `core.training.block_review` reviews. It begins when the
previous one closes -- or, for the very first Block, the first time
anything asks about this Program's cadence at all (`current_block_for`'s
own lazy-create, anchored on the caller's own `today`, never on
`program.created_at`'s wall-clock default -- see migration `0036`'s
header for why that distinction matters). It ends at whichever comes
first of two published-practice triggers, neither a tuned threshold
dressed as one:

    elapsed(block) >= 6 weeks               -- a block runs 4-6 weeks
    deload_candidate(program)                -- surveyed lifters deload
                                                 every 5.6 +/- 2.3 weeks

(https://pubmed.ncbi.nlm.nih.gov/38499934/, cited in ticket 113 and
LVTM-0033). `block_should_end` checks both independently -- either alone
is sufficient, and a brand-new Block with two stalled Slots ends exactly
as readily as a six-week-old Block with no stall at all.

⚠️ Nothing a closed-period fold reads lives on this table (LVTM-0024's
test is negative here -- see migration `0036`'s header), so `ended_on`
is a plain in-place write, never a versioned Supersede: a closed Block
has exactly one true closing date, and nothing ever needs to resolve
what its boundary looked like "as of" some earlier day.

⚠️ No wall-clock calls anywhere in this module -- every function that
needs "today" takes it as an explicit `today: date` parameter.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.training.programs import get_live_program_or_raise
from core.training.progression import deload_candidate

#: Published practice (ticket 113), not a tuned knob: a block runs 4-6
#: weeks conventionally, so 6 weeks is the OUTER edge, not a target.
BLOCK_MAX_WEEKS = 6
BLOCK_MAX_DAYS = BLOCK_MAX_WEEKS * 7


def period_key_for_block(block_id: int) -> str:
    """`fitness-<block_id>` -- the `coaching_note` namespace ticket 113
    specifies, kept here since the id it reads is this module's own
    row."""
    return f"fitness-{block_id}"


def _open_block_row(conn: sqlite3.Connection, program_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM training_block WHERE program_id = ? AND ended_on IS NULL "
        "ORDER BY id DESC LIMIT 1",
        (program_id,),
    ).fetchone()


def current_block_for(conn: sqlite3.Connection, program_id: int, today: date) -> sqlite3.Row:
    """The Program's currently OPEN Block, lazily creating the very
    first one -- anchored at `today` (the day it was first asked
    about), never at `program.created_at` -- if none exists yet.
    Idempotent: calling this twice for the same still-open Block just
    returns the same row both times."""
    get_live_program_or_raise(conn, program_id)
    existing = _open_block_row(conn, program_id)
    if existing is not None:
        return existing
    conn.execute(
        "INSERT INTO training_block (program_id, started_on) VALUES (?, ?)",
        (program_id, today.isoformat()),
    )
    conn.commit()
    row = _open_block_row(conn, program_id)
    assert row is not None  # just inserted, under this same connection
    return row


def block_should_end(conn: sqlite3.Connection, program_id: int, today: date) -> bool:
    """True iff the Program's current open Block has run its course --
    six elapsed weeks, OR `core.training.progression.deload_candidate`,
    whichever fires first. Both triggers are evaluated every call; this
    never caches or stores a verdict (LVTM-0006)."""
    block = current_block_for(conn, program_id, today)
    started_on = date.fromisoformat(str(block["started_on"]))
    elapsed_days = (today - started_on).days
    if elapsed_days >= BLOCK_MAX_DAYS:
        return True
    return deload_candidate(conn, program_id)


def close_block_and_open_next(
    conn: sqlite3.Connection, program_id: int, today: date
) -> tuple[int, int]:
    """Close the Program's current open Block as of `today` and open a
    fresh one starting the same day. Returns `(closed_block_id,
    new_block_id)` -- the closed id is what `core.training.block_review`
    namespaces its `coaching_note` entry under; the new Block is not
    due again until `block_should_end` says so against ITS OWN
    `started_on`, which is exactly what keeps a Block review a
    once-per-Block event rather than a once-per-call one."""
    block = current_block_for(conn, program_id, today)
    block_id = int(block["id"])
    conn.execute(
        "UPDATE training_block SET ended_on = ? WHERE id = ?",
        (today.isoformat(), block_id),
    )
    conn.execute(
        "INSERT INTO training_block (program_id, started_on) VALUES (?, ?)",
        (program_id, today.isoformat()),
    )
    conn.commit()
    new_block = _open_block_row(conn, program_id)
    assert new_block is not None  # just inserted, under this same connection
    return block_id, int(new_block["id"])
