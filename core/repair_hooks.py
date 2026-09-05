"""Shared "this write touched a closed period" hooks (tickets 26/27/30).

Factored out of `core.habit_log`/`core.habits`/`core.allowance_log`/
`core.allowances`/`core.entries`/`core.goals`/`core.task_due_dates`
purely to avoid restating the same two-call pattern -- `core.economy_level`'s
xp_high_water hook plus `core.coaching_regen_queue`'s regeneration queue
-- at each of this ticket's call sites, which would have pushed several
of those already-near-300-line files over this project's convention. Not
an ownership boundary of any kind: a caller still decides ADVANCE vs.
CORRECTION for itself (exactly as it already does for
`_advance_best_streak`/`_apply_correction_best_streak`); this module only
avoids repeating the deferred-import boilerplate and the "why" comment
`core.economy_level` needs at every one of those call sites.

⚠️ **Deferred imports of `core.economy_level`, always inside the function
bodies below, never at this module's own top scope.** `core.economy_level`
transitively imports every entity module this project's write paths live
in (`core.economy_fold` -> `core.economy_habit_units`/
`core.economy_allowance_units`/`core.economy_goal_task_units` ->
`core.habit_log`/`core.habits`/`core.allowance_log`/`core.allowances`/
`core.goals`/`core.items`/`core.task_due_dates`). A module-scope import
of `core.economy_level` *here* would be harmless in isolation, but every
caller of this module is one of those entity modules, so keeping the
import deferred is what lets this module itself be imported at ordinary
module scope from all of them without flipping the cycle onto whichever
one happens to load first -- the identical reasoning
`core.habits.correct_schedule` already documents for importing
`core.habit_log._apply_correction_best_streak` lazily.

`core.coaching_regen_queue` carries no such constraint (it only imports
the leaf modules `core.coaching_note`/`core.periods`), so it is imported
normally at the top of this file.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.coaching_regen_queue import (
    queue_regeneration_for_range,
    queue_regeneration_if_needed,
)


def on_backfill(conn: sqlite3.Connection, today: date, repaired_on: date) -> None:
    """The ordinary-progress/Backfill pair (LVTM-0025/LVTM-0027):
    `advance_xp_high_water` (`max(stored, fresh)` -- may only rise) plus
    queuing `repaired_on`'s month for a coaching-note regeneration."""
    from core.economy_level import advance_xp_high_water

    advance_xp_high_water(conn, today)
    queue_regeneration_if_needed(conn, repaired_on)


def on_correction(conn: sqlite3.Connection, today: date, repaired_on: date) -> None:
    """The Correction pair: `apply_correction_xp_high_water` (a pure
    re-fold -- may FALL) plus queuing `repaired_on`'s month for a
    coaching-note regeneration."""
    from core.economy_level import apply_correction_xp_high_water

    apply_correction_xp_high_water(conn, today)
    queue_regeneration_if_needed(conn, repaired_on)


def on_correction_range(
    conn: sqlite3.Connection, today: date, start: date, end_exclusive: date
) -> None:
    """The Correction pair for a Version-shaped repair
    (`correct_schedule`/`correct_bound`) whose effect spans a whole
    Version's coverage window `[start, end_exclusive)`, rather than one
    dated event: `apply_correction_xp_high_water` once (the fold it reads
    is global, not per-month, so calling it once is exactly as correct as
    calling it per-affected-month and does not repeat the full-database
    walk needlessly) plus queuing a regeneration for every affected
    CLOSED month."""
    from core.economy_level import apply_correction_xp_high_water

    apply_correction_xp_high_water(conn, today)
    queue_regeneration_for_range(conn, start, end_exclusive, today)


def on_forgone_change(conn: sqlite3.Connection, repaired_on: date) -> None:
    """Coaching-note regeneration ONLY -- for a write that can only ever
    move a closed month's *Forgone* total, never `earned`/`xp_high_water`.
    `core.goals.mark_missed` is the one caller: its single possible event
    is always Forgone, priced at `target_date`
    (`core.economy_goal_task_units.fold_goal_economy`'s own docstring --
    an overdue-but-still-Active Goal costs zero in every fold; only the
    explicit `mark_missed` call ever produces a Forgone unit). No
    xp_high_water call, for the identical reason `on_pause_change` has
    none: nothing here can move `_all_time_positive_xp`."""
    queue_regeneration_if_needed(conn, repaired_on)


def on_pause_change(
    conn: sqlite3.Connection, today: date, start: date, end_exclusive: date
) -> None:
    """Coaching-note regeneration ONLY, for `add_pause`/`void_pause`
    (habit and allowance alike) -- deliberately no xp_high_water hook.
    `core.economy_habit_units.fold_habit_economy`/
    `core.economy_allowance_units.fold_allowance_economy` both `continue`
    on a PAUSED period before ever building an earned `PricedEvent`, so
    adding or voiding a Pause can never move `_all_time_positive_xp` --
    calling the xp_high_water hook here would be a guaranteed-no-op
    full-database fold on every Pause write, exactly the "do not simply
    call the hook everywhere" trap this ticket's own brief warns against.
    A Pause still changes a period's Forgone/streak-break verdict (FAILED
    <-> PAUSED) that a coaching note's prose can reference, so the
    regeneration queue is still worth notifying."""
    queue_regeneration_for_range(conn, start, end_exclusive, today)
