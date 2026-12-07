"""Coaching note storage -- append-only per period, latest wins
(ticket 26; CONTEXT.md "Coaching note"; LVTM-0026).

⚠️ This is deliberately the *only* stored-because-it-cannot-be-re-derived
artifact in the whole economy: every other figure in this package folds
fresh from the domain logs on every read, but a coaching note's prose is
*generated*, not folded, so a repair to the period underneath it cannot
simply re-run a fold to fix it.

This module owns only the storage shape and the append-on-repair rule.
Generating the note's actual text, and deciding *when* to generate or
regenerate one, are phase 9's job entirely -- there is no LLM call
anywhere in this file.

`store_coaching_note` is a plain `INSERT`, always -- there is no
`update_coaching_note` and there never should be one. A Correction or
Backfill that moves the numbers underneath an existing note calls
`store_coaching_note` again for the *same* `period_key`; the old row is
never touched, so "the note you actually read stays readable" even after
the month it described has moved.
"""
from __future__ import annotations

import sqlite3


def store_coaching_note(conn: sqlite3.Connection, period_key: str, body: str) -> int:
    """Append a new coaching note for `period_key` -- the only write
    path this table has. `period_key` is an opaque, caller-defined
    string (phase 9's own convention, e.g. a `YYYY-MM` month key); this
    module has no opinion on its shape, only on how rows for the same
    key are ordered."""
    period_key = period_key.strip()
    if not period_key:
        raise ValueError("period_key must not be empty")
    body = body.strip()
    if not body:
        raise ValueError("coaching note body must not be empty")

    cursor = conn.execute(
        "INSERT INTO coaching_note (period_key, body) VALUES (?, ?)",
        (period_key, body),
    )
    note_id = cursor.lastrowid
    if note_id is None:
        raise RuntimeError("INSERT into coaching_note did not produce a row id")
    conn.commit()
    return note_id


def latest_coaching_note_for(conn: sqlite3.Connection, period_key: str) -> sqlite3.Row | None:
    """The newest row for `period_key` by `created_at` -- "latest by
    created_at is current" (CONTEXT.md "Coaching note"). `None` if no
    note has ever been generated for this period."""
    return conn.execute(
        "SELECT * FROM coaching_note WHERE period_key = ? "
        "ORDER BY created_at DESC, id DESC LIMIT 1",
        (period_key,),
    ).fetchone()


def all_coaching_notes_for(conn: sqlite3.Connection, period_key: str) -> list[sqlite3.Row]:
    """Every note ever generated for `period_key`, oldest first -- the
    full supersede history, for a UI that wants to show "this note was
    revised" rather than only the current text."""
    return conn.execute(
        "SELECT * FROM coaching_note WHERE period_key = ? ORDER BY created_at, id",
        (period_key,),
    ).fetchall()
