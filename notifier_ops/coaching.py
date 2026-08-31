"""The monthly coaching note -- LLM-written prose on a deterministic
schedule (CONTEXT.md "Coaching note"; TIQ-0003 resolved, not
superseded), plus the regeneration queue a repaired month enqueues into.

⚠️ **Beside TIQ-0003, not against it.** The schedule (the 1st of the
month) is fixed and deterministic; only the *prose* is model-written.
Uses the exact same `ModelCaller` protocol shape as
`bot_ops.classifier.ModelCaller` (`Callable[[str], str]`) -- reused
directly, not re-declared, so this phase does not invent a second model-
calling convention.

⚠️ **The regeneration "queue" is a plain table, not a task queue.**
See `migrations/0016_coaching_note_regen_queue.sql`'s own header comment
for the full mechanism and its one flagged gap: nothing in this
codebase's Correction/Backfill write paths calls `queue_regeneration` yet,
because every one of those call sites lives in a phase 1-8 file this
phase was told not to modify. This module builds and fully tests the
queue and its drain function; wiring the five real call sites is the
remaining, explicitly flagged integration step.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from bot_ops.classifier import ModelCaller
from core.coaching_note import store_coaching_note

# ⚠️ Forgone XP used here is DISPLAY, not RANKING -- summarizing a closed
# month's prose, never gating or ordering a push. `stake.py`'s own "never
# read forgone XP" rule (LVTM-0023) is scoped to Stake ranking
# specifically; it does not forbid showing the figure in commentary
# (LVTM-0015's own split: "importance decides what is worth showing;
# only answerability decides what is worth interrupting for"). A future
# blanket "no forgone import anywhere in notifier_ops" grep would flag
# this import as a false positive -- it is not one.
from core.economy_fold import forgone as economy_forgone
from core.economy_fold import growth as economy_growth
from core.economy_fold import lost as economy_lost
from core.economy_level import level
from notifier_ops.sent import NO_ENTITY, record_sent, was_sent

COACHING_NOTE_KIND = "coaching_note"


def period_key_for(month_start: date) -> str:
    return f"{month_start.year:04d}-{month_start.month:02d}"


def month_start_for(period_key: str) -> date:
    year_str, month_str = period_key.split("-")
    return date(int(year_str), int(month_str), 1)


def _month_end(month_start: date) -> date:
    if month_start.month == 12:
        next_start = date(month_start.year + 1, 1, 1)
    else:
        next_start = date(month_start.year, month_start.month + 1, 1)
    return next_start - timedelta(days=1)


def previous_month_start(today: date) -> date:
    """The 1st of the month that just closed, as seen from `today`."""
    if today.month == 1:
        return date(today.year - 1, 12, 1)
    return date(today.year, today.month - 1, 1)


def should_generate_coaching_note(conn: sqlite3.Connection, today: date) -> bool:
    """True on the 1st of the month, for the month that just closed, if
    it has not already been generated (07 D6/D9's own `coaching_note`
    dedupe kind, keyed on that closed month's start)."""
    if today.day != 1:
        return False
    month_start = previous_month_start(today)
    return not was_sent(conn, COACHING_NOTE_KIND, NO_ENTITY, month_start.isoformat())


def _build_prompt(conn: sqlite3.Connection, month_start: date, month_end: date, today: date) -> str:
    growth = economy_growth(conn, month_start, month_end, today)
    lost = economy_lost(conn, month_start, month_end, today)
    forgone = economy_forgone(conn, month_start, month_end, today)
    current_level = level(conn, today)
    return (
        "Write a short, specific coaching note (a few sentences, it must fit a single "
        f"Telegram message) summarizing {period_key_for(month_start)}: "
        f"Growth={growth} XP, Lost={lost} XP, Forgone={forgone} XP, Level={current_level}."
    )


def generate_coaching_note(conn: sqlite3.Connection, month_start: date, model: ModelCaller, today: date) -> str:
    """Calls `model` once, stores the result via
    `core.coaching_note.store_coaching_note` (append-only, never an
    update -- ticket 26's own rule), and records the monthly send guard.
    Never called automatically outside `should_generate_coaching_note`'s
    own true case or a queued regeneration."""
    month_end = _month_end(month_start)
    prompt = _build_prompt(conn, month_start, month_end, today)
    body = model(prompt).strip()
    store_coaching_note(conn, period_key_for(month_start), body)
    if not was_sent(conn, COACHING_NOTE_KIND, NO_ENTITY, month_start.isoformat()):
        record_sent(conn, COACHING_NOTE_KIND, NO_ENTITY, month_start.isoformat(), today.isoformat())
    return body


# ---------------------------------------------------------------------------
# Regeneration queue
# ---------------------------------------------------------------------------


def queue_regeneration(conn: sqlite3.Connection, period_key: str, requested_at: str) -> int:
    """Enqueue "regenerate the coaching note for this month" -- called
    (once real wiring exists, see this module's own docstring) by a
    Correction/Backfill landing after a note already exists for
    `period_key`. Never blocks the write that triggered it."""
    cursor = conn.execute(
        "INSERT INTO coaching_note_regen_queue (period_key, requested_at) VALUES (?, ?)",
        (period_key, requested_at),
    )
    row_id = cursor.lastrowid
    if row_id is None:
        raise RuntimeError("INSERT into coaching_note_regen_queue did not produce a row id")
    conn.commit()
    return row_id


def pending_regenerations(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM coaching_note_regen_queue WHERE processed_at IS NULL ORDER BY id"
    ).fetchall()


def _mark_processed(conn: sqlite3.Connection, queue_id: int, processed_at: str) -> None:
    conn.execute(
        "UPDATE coaching_note_regen_queue SET processed_at = ? WHERE id = ?",
        (processed_at, queue_id),
    )
    conn.commit()


def process_due_regenerations(conn: sqlite3.Connection, today: date, model: ModelCaller) -> list[str]:
    """Drains every pending regeneration, generating (and appending, per
    `core.coaching_note`'s own append-only rule) a fresh note for each
    `period_key` -- `run_forever`'s own periodic tick calls this, never
    the write path that enqueued the work. Returns the new note bodies,
    oldest-queued first."""
    bodies = []
    for row in pending_regenerations(conn):
        month_start = month_start_for(str(row["period_key"]))
        month_end = _month_end(month_start)
        prompt = _build_prompt(conn, month_start, month_end, today) + " (revised after a correction)"
        body = model(prompt).strip()
        store_coaching_note(conn, str(row["period_key"]), body)
        _mark_processed(conn, int(row["id"]), today.isoformat())
        bodies.append(body)
    return bodies
