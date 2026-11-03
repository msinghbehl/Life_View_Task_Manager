"""The heatmap Mark -- one calendar day's `satisfied / required`, the XP
economy drawn a second way (ticket 26; LVTM-0022; CONTEXT.md "Mark").

`required(day)` = every Habit/Allowance period **closing** that day, plus
every dated Task **due** that day. `satisfied(day)` = however many of
those were met. Six states -- `NOTHING_DUE`, `NONE_MET`, `PARTIAL`,
`ALL_SATISFIED`, `SHIELDED`, `PAUSED` -- reusing the exact same per-
entity fold this phase already built for XP (`core.economy.habit_units`,
`core.economy.allowance_units`), because LVTM-0022's whole point is that
the Mark and the XP fold **cannot** disagree about the same day: they are
two renderings of one fold, not two separate accounts of the same life.

⚠️ **`NOTHING_DUE` and `NONE_MET` are genuinely distinct states -- "the
single most important assertion in this phase"** (the ticket's own
words). A day with zero required Periods/Tasks is `NOTHING_DUE`; a day
with one or more required Periods/Tasks, none of which were satisfied, is
`NONE_MET`. Conflating the two makes a deliberate rest day read as a
failure.

A dateless Task completion contributes to no Mark at all, exactly as it
earns no XP (LVTM-0013). A Breach gets no state of its own -- the
overshoot is a separate, on-tap detail this phase does not render
(phase 7's job); the Mark only ever asks "was this Period's *verdict*
met", never "by how much did it miss".

⚠️ **LVTM-0024 fix**: `_dated_tasks_due_on` used to read `item.due_date`
(the live, current-value column) directly -- a plain mutable field a
later re-date or clear could rewrite, flipping an already-CLOSED day's
Mark from `NONE_MET` back to `NOTHING_DUE`. It now resolves each
Task's due date **as of `d`** via `core.task_due_dates
.resolve_due_date_as_of`, which reads the due-date Version in force on
`d` rather than whatever the Task is configured to today.

⚠️ No wall-clock calls anywhere in this module -- `mark_for_day` takes
the day to evaluate as an explicit parameter.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from enum import Enum
from fractions import Fraction

from core.allowance_log import period_outcomes_for as allowance_period_outcomes_for
from core.economy.allowance_units import _allowance_period_grid
from core.economy.habit_units import _habit_period_grid, _live_completions
from core.habit_log import period_outcomes_for as habit_period_outcomes_for
from core.habits import ScheduleKind, schedule_versions_for
from core.liveness import in_force_on
from core.period_outcomes import FoldedOutcome, fold_period_outcomes
from core.task_due_dates import all_item_ids_with_any_due_date_version, resolve_due_date_as_of
from core.training.completeness import habit_period_completeness
from core.versions import resolve_as_of


class MarkState(Enum):
    """The six states a calendar day's Mark can settle into
    (LVTM-0022). Ordering here has no display meaning -- a widget picks
    its own glyph per state; this is purely the vocabulary."""

    NOTHING_DUE = "nothing_due"
    NONE_MET = "none_met"
    PARTIAL = "partial"
    ALL_SATISFIED = "all_satisfied"
    SHIELDED = "shielded"
    PAUSED = "paused"


def _ids(conn: sqlite3.Connection, table: str, area_id: int | None) -> list[int]:
    """`table` is a literal from this module, never caller input."""
    if area_id is None:
        rows = conn.execute(f"SELECT id FROM {table} ORDER BY id").fetchall()
    else:
        rows = conn.execute(f"SELECT id FROM {table} WHERE area_id = ? ORDER BY id", (area_id,)).fetchall()
    return [r["id"] for r in rows]


def _all_habit_ids(conn: sqlite3.Connection, area_id: int | None = None) -> list[int]:
    return _ids(conn, "habit", area_id)


def _all_allowance_ids(conn: sqlite3.Connection, area_id: int | None = None) -> list[int]:
    return _ids(conn, "allowance", area_id)


def _habit_verdicts_closing_on(
    conn: sqlite3.Connection, d: date, area_id: int | None = None
) -> list[tuple[FoldedOutcome, Fraction]]:
    """Every Habit period that **closes exactly on** `d`, folded to its
    `FoldedOutcome`, paired with its graded satisfaction (LVTM-0034,
    ticket 109) -- `Fraction(1)` for every outcome except a MET period
    whose Habit links a graded Program, where it is
    `core.training.completeness.habit_period_completeness` averaged
    across the completions that satisfied it. Reuses
    `core.economy.habit_units`'s own period-grid/completions
    reconstruction (already the single mirror of `core.habit_log`'s walk)
    rather than a third copy of the same loop, so the Mark can never
    disagree with the XP fold about how satisfied a graded day was
    (LVTM-0022). Skips soft-deleted Habits that are not in force on `d`."""
    verdicts: list[tuple[FoldedOutcome, Fraction]] = []
    as_of = d + timedelta(days=1)
    for habit_id in _all_habit_ids(conn, area_id):
        if not in_force_on(conn, "habit", habit_id, d):
            continue
        schedule_versions = schedule_versions_for(conn, habit_id)
        kind = ScheduleKind(schedule_versions[0]["schedule_kind"])
        periods = _habit_period_grid(conn, habit_id, as_of)
        raw_outcomes = habit_period_outcomes_for(conn, habit_id, as_of)
        if len(periods) != len(raw_outcomes):  # pragma: no cover - drift guard
            raise RuntimeError(f"habit {habit_id}: heatmap period grid drift")
        fold = fold_period_outcomes(raw_outcomes)
        completions = _live_completions(conn, habit_id) if kind is ScheduleKind.N_PER_WEEK else []
        for period, outcome in zip(periods, fold.outcomes):
            if period.end != d:
                continue
            if outcome is not FoldedOutcome.MET:
                verdicts.append((outcome, Fraction(1)))
                continue
            if kind is ScheduleKind.WEEKDAY_SET:
                completion_dates = [period.end]
            else:
                version = resolve_as_of(schedule_versions, period.start)
                target = int(version["n_per_week"])  # type: ignore[arg-type]
                in_period = [c for c in completions if period.start <= c <= period.end]
                completion_dates = in_period[:target]
            satisfaction = habit_period_completeness(conn, habit_id, completion_dates)
            verdicts.append((outcome, satisfaction))
    return verdicts


def _allowance_verdicts_closing_on(
    conn: sqlite3.Connection, d: date, area_id: int | None = None
) -> list[FoldedOutcome]:
    """Every Allowance period that **closes exactly on** `d`, folded to its
    `FoldedOutcome`. Skips soft-deleted Allowances that are not in force on `d`."""
    verdicts: list[FoldedOutcome] = []
    as_of = d + timedelta(days=1)
    for allowance_id in _all_allowance_ids(conn, area_id):
        if not in_force_on(conn, "allowance", allowance_id, d):
            continue
        periods = _allowance_period_grid(conn, allowance_id, as_of)
        raw_outcomes = allowance_period_outcomes_for(conn, allowance_id, as_of)
        if len(periods) != len(raw_outcomes):  # pragma: no cover - drift guard
            raise RuntimeError(f"allowance {allowance_id}: heatmap period grid drift")
        fold = fold_period_outcomes(raw_outcomes)
        for period, outcome in zip(periods, fold.outcomes):
            if period.end == d:
                verdicts.append(outcome)
    return verdicts


def _dated_tasks_due_on(
    conn: sqlite3.Connection, d: date, area_id: int | None = None
) -> list[bool]:
    """One `True`/`False` (met/not-met) per dated Task due exactly on
    `d` -- `True` iff it was completed (LVTM-0022 asks only "was the
    Task done", never "was it done on time"; a heatmap cell has no
    concept of a Task's own miss-by-deadline nuance, that belongs to
    `core.economy.goal_task_units`'s Forgone fold instead).

    Walks every Item that has ever had a due date recorded (LVTM-0024;
    see this module's docstring) rather than querying the live
    `item.due_date` column, and resolves each one's due date *as of `d`*
    -- an Item re-dated or cleared after `d` must not change what `d`
    itself already showed as due. Skips soft-deleted Tasks that are not
    in force on `d`."""
    due_on_d: list[bool] = []
    for item_id in all_item_ids_with_any_due_date_version(conn):
        row = conn.execute("SELECT kind, status, area_id FROM item WHERE id = ?", (item_id,)).fetchone()
        if row is None or row["kind"] != "Task":
            continue
        if area_id is not None and row["area_id"] != area_id:
            continue
        if not in_force_on(conn, "item", item_id, d):
            continue
        if resolve_due_date_as_of(conn, item_id, d) != d:
            continue
        due_on_d.append(row["status"] == "Done")
    return due_on_d


def mark_for_day(conn: sqlite3.Connection, d: date, area_id: int | None = None) -> MarkState:
    """The Mark for one calendar day -- `satisfied / required`, drawn as
    one of six states (LVTM-0022).

    ⚠️ `area_id=None` (every caller but the Areas hub) is the global Mark,
    unchanged. A given `area_id` folds only that Area's Habits, Allowances
    and dated Tasks through the identical per-entity fold, so the hub's
    week dots are the same economy cut by Area, never a second account.

    A `PAUSED` verdict is excluded from both `required` and `satisfied`
    -- "nothing was due" (LVTM-0014) is treated exactly like a
    non-scheduled day, not like a failure that happens to be forgiven.
    If *every* required Period that closed on `d` was Paused (and no
    dated Task was due), the day's own state is `PAUSED` -- distinct
    from `NOTHING_DUE`, which means no Period/Task existed to be paused
    at all.

    A day mixing a `SHIELDED` Period with a genuine `FAILED` one (one
    Habit's failure absorbed by a shield, a different Allowance's Cap
    genuinely breached, same day) resolves to `PARTIAL`, never
    `SHIELDED` outright -- `SHIELDED` is reserved for a day where every
    non-paused required thing was met-or-shielded and at least one was
    actually shielded; a real, un-cushioned failure elsewhere on the
    same day means the day was not a clean pass, cushion or not.

    ⚠️ **Ticket 109 (LVTM-0034): a MET Habit period's contribution to
    `met_count` is its graded satisfaction, a `Fraction` in `[0, 1]`, not
    a flat `1`.** A half-finished gym Session therefore darkens this
    day's cell less than a complete one, and a ticked-but-unlogged gym
    day reads exactly like `NONE_MET` even though the Habit's own streak
    verdict says `MET` -- "the Mark is the economy drawn" (LVTM-0022),
    applied to the same fractional contribution `core.economy.habit_units`
    prices. Every other outcome (FAILED/SHIELDED/PAUSED, and every
    non-graded MET period) contributes exactly as before -- `Fraction(1)`
    is `== 1` and arithmetic with it is unchanged."""
    habit_entries = _habit_verdicts_closing_on(conn, d, area_id)
    allowance_outcomes = _allowance_verdicts_closing_on(conn, d, area_id)
    task_met = _dated_tasks_due_on(conn, d, area_id)

    habit_outcomes = [o for o, _ in habit_entries]
    all_outcomes = habit_outcomes + allowance_outcomes
    total_periods = len(all_outcomes)

    non_paused_habit = [(o, s) for o, s in habit_entries if o is not FoldedOutcome.PAUSED]
    non_paused_allowance = [o for o in allowance_outcomes if o is not FoldedOutcome.PAUSED]
    required_count = len(non_paused_habit) + len(non_paused_allowance) + len(task_met)

    if total_periods == 0 and not task_met:
        return MarkState.NOTHING_DUE
    if required_count == 0:
        # Every Period closing today was Paused, and no dated Task was
        # due -- a holiday, not an absence of anything to hold.
        return MarkState.PAUSED

    met_count: Fraction = sum(
        (s for o, s in non_paused_habit if o is FoldedOutcome.MET), Fraction(0)
    )
    met_count += sum(1 for o in non_paused_allowance if o is FoldedOutcome.MET)
    met_count += sum(task_met)
    shielded_count = sum(1 for o, _ in non_paused_habit if o is FoldedOutcome.SHIELDED) + sum(
        1 for o in non_paused_allowance if o is FoldedOutcome.SHIELDED
    )
    failed_count = required_count - met_count - shielded_count

    if met_count == 0 and shielded_count == 0:
        return MarkState.NONE_MET
    if shielded_count > 0 and met_count == 0 and failed_count == 0:
        return MarkState.SHIELDED
    if met_count == required_count:
        return MarkState.ALL_SATISFIED
    return MarkState.PARTIAL
