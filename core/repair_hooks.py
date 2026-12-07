"""Shared "this write touched a closed period" hooks (tickets 27/30).

Each hook queues the affected month(s) for a coaching-note regeneration
(`core.coaching_regen_queue`) and does nothing else. Since LVTM-0040 the
Level and every Best are folds of the log, read fresh, so a write has no
stored figure to re-fold or hold: the XP high-water hook these functions
once carried is gone (LVTM-0027, superseded).

Correction and Backfill stay two named acts at every call site -- they
mean different things to the person logging, and the UI keeps them
separate (LVTM-0025, as amended by LVTM-0040) -- so `on_backfill` and
`on_correction` remain two functions even though they now do the same
thing. A caller still decides which act it is; nothing infers one from
the size of the change. `today` is kept on the signatures so a call site
reads the same whichever act it is, and so a hook that needs the clock
again does not have to touch every caller.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.coaching_regen_queue import (
    queue_regeneration_for_range,
    queue_regeneration_if_needed,
)


def on_backfill(conn: sqlite3.Connection, today: date, repaired_on: date) -> None:
    """The ordinary-progress/Backfill hook: queue `repaired_on`'s month
    for a coaching-note regeneration."""
    del today
    queue_regeneration_if_needed(conn, repaired_on)


def on_correction(conn: sqlite3.Connection, today: date, repaired_on: date) -> None:
    """The Correction hook: queue `repaired_on`'s month for a
    coaching-note regeneration."""
    del today
    queue_regeneration_if_needed(conn, repaired_on)


def on_correction_range(
    conn: sqlite3.Connection, today: date, start: date, end_exclusive: date
) -> None:
    """The Correction hook for a Version-shaped repair
    (`correct_schedule`/`correct_bound`) whose effect spans a whole
    Version's coverage window `[start, end_exclusive)`, rather than one
    dated event: queue a regeneration for every affected CLOSED month."""
    queue_regeneration_for_range(conn, start, end_exclusive, today)


def on_forgone_change(conn: sqlite3.Connection, repaired_on: date) -> None:
    """Coaching-note regeneration for a write that can only ever move a
    closed month's *Forgone* total. `core.goals.mark_missed` is the one
    caller: its single possible event is always Forgone, priced at
    `target_date` (`core.economy.goal_task_units.fold_goal_economy`'s own
    docstring -- an overdue-but-still-Active Goal costs zero in every
    fold; only the explicit `mark_missed` call ever produces a Forgone
    unit)."""
    queue_regeneration_if_needed(conn, repaired_on)


def on_pause_change(
    conn: sqlite3.Connection, today: date, start: date, end_exclusive: date
) -> None:
    """Coaching-note regeneration for `add_pause`/`void_pause` (habit and
    allowance alike). A Pause still changes a period's Forgone/streak-break
    verdict (FAILED <-> PAUSED) that a coaching note's prose can reference,
    so the regeneration queue is worth notifying."""
    queue_regeneration_for_range(conn, start, end_exclusive, today)
