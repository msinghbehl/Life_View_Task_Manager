"""`Unclassified`: raw captured text held after the classifier failed
twice (phase 8, ticket 29; CONTEXT.md "Unclassified"). Its own state,
deliberately not an Item -- it is not yet known *what* the message is,
so filing it as a Note would assert something untrue.

Plain CRUD only, on purpose: the actual Retry orchestration (re-running
the classifier against `raw_text`, then dispatching whatever it returns
through `bot_ops.execute`) lives in `bot_ops.unclassified_ops`, not here.
`core/` never imports `bot_ops/` -- it is the foundation layer everything
else, including the classifier, is built on -- so the one function that
genuinely needs the classifier could not live in this module without
inverting that dependency. This module only ever reads and writes the
`unclassified` table.

⚠️ No wall-clock calls anywhere in this module -- `created_at`/`resolved_at`
use SQLite's own `strftime('now')`, matching every other soft-delete
timestamp in this schema (`item.deleted_at`, `entry.voided_at`, ...);
nothing here needs an explicit `today` parameter because nothing here
folds a period or judges a date.
"""
from __future__ import annotations

import sqlite3

ResolvedVia = str  # "retried" | "sorted_manually" -- see migration's CHECK


def hold_unclassified(
    conn: sqlite3.Connection,
    raw_text: str,
    failure_reason: str | None = None,
    from_voice: bool = False,
    transcript: str | None = None,
) -> int:
    """Hold a message the classifier could not turn into Operations after
    two attempts. Never dropped, never filed as an Item or a Note.

    When from_voice=True, stores the voice origin and verbatim transcript
    so that a later /retry can honor the confirmation gate (33)."""
    raw_text = raw_text.strip()
    if not raw_text:
        raise ValueError("Unclassified raw_text must not be empty")

    cursor = conn.execute(
        "INSERT INTO unclassified (raw_text, failure_reason, from_voice, transcript) VALUES (?, ?, ?, ?)",
        (raw_text, failure_reason, 1 if from_voice else 0, transcript),
    )
    row_id = cursor.lastrowid
    if row_id is None:
        raise RuntimeError("INSERT into unclassified did not produce a row id")
    conn.commit()
    return row_id


def get_unclassified(conn: sqlite3.Connection, unclassified_id: int) -> sqlite3.Row | None:
    """The row, resolved or not -- soft-delete-shaped (LVTM-0002): a
    resolved row is never removed, only marked."""
    return conn.execute(
        "SELECT * FROM unclassified WHERE id = ?", (unclassified_id,)
    ).fetchone()


def get_unclassified_or_raise(conn: sqlite3.Connection, unclassified_id: int) -> sqlite3.Row:
    row = get_unclassified(conn, unclassified_id)
    if row is None:
        raise ValueError(f"Unclassified id={unclassified_id} does not exist")
    return row


def list_live_unclassified(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Every still-open Unclassified row, oldest first -- the queue-drain
    order Today's inbox row and `/inbox` both read, surfaced **above**
    `Unsorted` (04 D8): a held row might be an Entry under-counting a
    gauge, or a Completion whose streak breaks at midnight."""
    return conn.execute(
        "SELECT * FROM unclassified WHERE resolved_at IS NULL ORDER BY created_at, id"
    ).fetchall()


def mark_resolved(conn: sqlite3.Connection, unclassified_id: int, *, via: ResolvedVia) -> None:
    """Resolve a row in place -- never hard-deleted. `via='retried'`
    means a Retry finally classified it; `via='sorted_manually'` means
    the user dismissed the raw row after handling it by hand (18 D1's
    "Sort manually" affordance)."""
    if via not in ("retried", "sorted_manually"):
        raise ValueError(f"unknown resolution {via!r} -- must be 'retried' or 'sorted_manually'")
    row = get_unclassified_or_raise(conn, unclassified_id)
    if row["resolved_at"] is not None:
        raise ValueError(f"unclassified id={unclassified_id} is already resolved")

    conn.execute(
        "UPDATE unclassified SET resolved_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now'), "
        "resolved_via = ? WHERE id = ?",
        (via, unclassified_id),
    )
    conn.commit()


def update_failure_reason(conn: sqlite3.Connection, unclassified_id: int, failure_reason: str) -> None:
    """Overwrite the diagnostic reason after a failed Retry attempt --
    the row stays live (`resolved_at` untouched); this only refreshes
    *why* the most recent attempt failed."""
    get_unclassified_or_raise(conn, unclassified_id)
    conn.execute(
        "UPDATE unclassified SET failure_reason = ? WHERE id = ?",
        (failure_reason, unclassified_id),
    )
    conn.commit()
