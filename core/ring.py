"""The ring: which Card a Program's next Session gets (ticket 107b;
LVTM-0032).

**A fold, never a stored cursor** (LVTM-0006): `next_card` computes
`cards[finished_sessions % len(cards)]` fresh on every call, where
`finished_sessions` is a plain `COUNT(*)` over live, finished Sessions
for the Program. No column anywhere stores this count or an index into
`cards` -- voiding a finished Session (soft-deleting it) therefore
rewinds the ring by itself, with no separate "undo" logic needed.

⚠️ **No date ever enters this computation.** Nothing here reads
`occurred_on`, `opened_at`, `finished_at`'s value beyond IS NULL/IS NOT
NULL, or any wall clock -- the Gym Habit this Program may be linked to is
already `n_per_week` with no weekday set (see ADR
`docs/adr/0032-a-session-freezes-the-next-card-in-the-rotation.md`), so a
calendar answer would have to invent a schedule the commitment
deliberately does not have. Skipping nine days and then finishing a
Session advances the ring by exactly one step, the same as finishing it
the very next day.

⚠️ **An abandoned (opened but never finished) Session does not advance
the ring** -- `finished_at IS NOT NULL` is the sole advance condition,
matching `core.habit_log`'s `voided_at IS NULL`-style filtering
convention for "does this row count".
"""
from __future__ import annotations

import sqlite3

from core.training.programs import get_live_program_or_raise, live_cards_for_program


def _finished_session_count(conn: sqlite3.Connection, program_id: int) -> int:
    """`COUNT(*)` of this Program's live, finished Sessions -- the one
    number the whole ring is folded from. Deliberately excludes voided
    Sessions (`deleted_at IS NULL`) so that voiding one rewinds the ring,
    and excludes still-open ones (`finished_at IS NOT NULL`) so that an
    abandoned Session never advances it."""
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM session "
        "WHERE program_id = ? AND finished_at IS NOT NULL AND deleted_at IS NULL",
        (program_id,),
    ).fetchone()
    return int(row["n"])


def next_card(conn: sqlite3.Connection, program_id: int) -> sqlite3.Row:
    """The Card `core.training.sessions.open_session` should freeze onto a new
    Session for this Program: `cards[finished_sessions % len(cards)]`,
    cards ordered by `position`.

    Raises `ValueError` if the Program has no live Cards to rotate
    through -- there is nothing sensible to open a Session against.

    ⚠️ **Validates the Program is live FIRST, before ever looking at its
    Cards.** `delete_program` does not cascade to Cards (they simply stop
    being reachable through a live Program, per `core.training.programs`'s own
    docstring), so a soft-deleted Program can still have live Cards --
    checking `cards` first and only validating the Program on the empty
    branch let `next_card(conn, deleted_program_id)` silently return a
    real Card for a dead Program instead of raising."""
    get_live_program_or_raise(conn, program_id)
    cards = live_cards_for_program(conn, program_id)
    if not cards:
        raise ValueError(f"program {program_id} has no live cards to rotate through")

    finished = _finished_session_count(conn, program_id)
    return cards[finished % len(cards)]
