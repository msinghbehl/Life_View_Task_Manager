"""What every live Habit's and Allowance's most-recently-**closed**
period settled into, plus the XP magnitude that closing destroyed --
the one shared primitive `notifier_ops.backfill_candidates` (the
`FAILED` case) and `notifier_ops.facts` (the `SHIELDED` case) both need,
so the two never re-derive it differently (phase 9, ticket 30).

⚠️ **Reuses phase 3/4/5's own folds verbatim, never reimplements
period-closing logic.** `core.habit_log.period_outcomes_for` /
`core.allowance_log.period_outcomes_for` (phase 3/4, not editable by this
phase) supply the raw `[met|failed|paused]` sequence; `core.period_outcomes
.fold_period_outcomes` (phase 3, not editable) runs the one shield fold
over it. The only thing reconstructed here is the *period boundary* of
the last entry, via the same private-helper-reuse convention this
codebase already established across a module split (`core.habits
.correct_schedule` importing `core.habit_log._apply_correction_best_streak`;
`core.economy.habit_units`/`core.economy.allowance_units` importing
nothing private from phase 3/4 but rebuilding the grid with *public*
primitives instead) -- here the grid itself already exists, built by
phase 5's `core.economy.habit_units._habit_period_grid` /
`core.economy.allowance_units._allowance_period_grid`, so this module
imports those two private helpers directly rather than rebuilding a
third copy of the same walk.

Magnitude reuses `core.economy.price.streak_break_loss` **indirectly**,
by reading it off `core.economy.habit_units.fold_habit_economy` /
`core.economy.allowance_units.fold_allowance_economy`'s own `breaks`
list -- both fold functions already call `streak_break_loss(banked)`
internally with the correct as-of-date-priced `banked_xp`; recomputing
that sum here would be exactly the reimplementation LVTM-0014's own
"for the next engineer" note warns against.

⚠️ No wall-clock calls anywhere in this module -- every function takes
`today` explicitly.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date

from core.allowance_log import period_outcomes_for as allowance_period_outcomes_for
from core.economy.allowance_units import _allowance_period_grid, fold_allowance_economy
from core.economy.habit_units import _habit_period_grid, fold_habit_economy
from core.economy.price import round_xp
from core.habit_log import period_outcomes_for as habit_period_outcomes_for
from core.period_outcomes import FoldedOutcome, fold_period_outcomes


@dataclass(frozen=True)
class LastClose:
    """What the most recently closed period of one Habit or Allowance
    settled into, and (only when it FAILED) the XP that break destroyed."""

    entity_table: str  # "habit" | "allowance"
    entity_id: int
    name: str
    outcome: FoldedOutcome
    period_start: date
    period_end: date
    break_magnitude: int  # 0 unless outcome is FAILED and something was banked


def _habit_all_closes(conn: sqlite3.Connection, row: sqlite3.Row, today: date) -> list[LastClose]:
    """Every closed period for one Habit, oldest first -- not just the
    tail. ⚠️ Review fix: an earlier version returned only `outcomes[-1]`,
    so a Habit that failed two periods in a row before the notifier next
    ran (e.g. a missed Check-in window) silently lost the older break --
    it was never a Backfill candidate, never recorded in
    `notifications_sent`, and could never resurface, contradicting this
    phase's own "a missed window costs nothing, questions reappear
    tomorrow free" guarantee (ticket 30 "Windows"; LVTM-0023 D7's
    "exclusion is deferral, not deletion"). Returning the full history
    and letting the caller (`backfill_candidates`) filter by
    `notifications_sent` per-period, exactly as it already does for a
    single tail period, closes that gap with no new dedupe mechanism."""
    habit_id = int(row["id"])
    raw = habit_period_outcomes_for(conn, habit_id, today)
    if not raw:
        return []
    fold = fold_period_outcomes(raw)
    periods = _habit_period_grid(conn, habit_id, today)
    if len(periods) != len(raw):  # pragma: no cover - drift guard, mirrors phase 5's own assertion
        raise RuntimeError(
            f"habit {habit_id}: notifier period grid ({len(periods)}) disagrees with "
            f"core.habit_log.period_outcomes_for ({len(raw)})"
        )
    econ = fold_habit_economy(conn, habit_id, today)
    # ⚠️ `round_xp` because `break_magnitude` is typed `int` and
    # `PricedEvent.xp` is an exact `Fraction` since ticket 59. No test
    # exercised a nonzero-streak break through this path, so it was
    # latent -- it would have surfaced the first time a real streak
    # broke after any streak > 0. Same boundary as `core.sweep`.
    magnitude_by_end = {b.on: round_xp(b.xp) for b in econ.breaks}

    return [
        LastClose(
            entity_table="habit",
            entity_id=habit_id,
            name=str(row["name"]),
            outcome=outcome,
            period_start=period.start,
            period_end=period.end,
            break_magnitude=magnitude_by_end.get(period.end, 0) if outcome is FoldedOutcome.FAILED else 0,
        )
        for period, outcome in zip(periods, fold.outcomes, strict=True)
    ]


def _allowance_all_closes(conn: sqlite3.Connection, row: sqlite3.Row, today: date) -> list[LastClose]:
    """Every closed period for one Allowance, oldest first -- see
    `_habit_all_closes`'s docstring for why not just the tail."""
    allowance_id = int(row["id"])
    raw = allowance_period_outcomes_for(conn, allowance_id, today)
    if not raw:
        return []
    fold = fold_period_outcomes(raw)
    periods = _allowance_period_grid(conn, allowance_id, today)
    if len(periods) != len(raw):  # pragma: no cover - drift guard
        raise RuntimeError(
            f"allowance {allowance_id}: notifier period grid ({len(periods)}) disagrees "
            f"with core.allowance_log.period_outcomes_for ({len(raw)})"
        )
    econ = fold_allowance_economy(conn, allowance_id, today)
    # ⚠️ `round_xp` because `break_magnitude` is typed `int` and
    # `PricedEvent.xp` is an exact `Fraction` since ticket 59. No test
    # exercised a nonzero-streak break through this path, so it was
    # latent -- it would have surfaced the first time a real streak
    # broke after any streak > 0. Same boundary as `core.sweep`.
    magnitude_by_end = {b.on: round_xp(b.xp) for b in econ.breaks}

    return [
        LastClose(
            entity_table="allowance",
            entity_id=allowance_id,
            name=str(row["name"]),
            outcome=outcome,
            period_start=period.start,
            period_end=period.end,
            break_magnitude=magnitude_by_end.get(period.end, 0) if outcome is FoldedOutcome.FAILED else 0,
        )
        for period, outcome in zip(periods, fold.outcomes, strict=True)
    ]


def all_closes(conn: sqlite3.Connection, today: date) -> list[LastClose]:
    """Every live Habit's and Allowance's ENTIRE closed-period history,
    oldest first per entity -- the primitive `backfill_candidates` needs
    so a compound break (two failed periods before the notifier next
    runs) can surface both, not just the most recent. Skips any entity
    with no closed period yet (created today, or whose only period is
    still open)."""
    closes: list[LastClose] = []
    for row in conn.execute("SELECT id, name FROM habit_live ORDER BY id").fetchall():
        closes.extend(_habit_all_closes(conn, row, today))
    for row in conn.execute("SELECT id, name FROM allowance_live ORDER BY id").fetchall():
        closes.extend(_allowance_all_closes(conn, row, today))
    return closes


def all_last_closes(conn: sqlite3.Connection, today: date) -> list[LastClose]:
    """Every live Habit's and Allowance's most-recently-closed period
    only -- what `notifier_ops.facts`' single "a streak just broke"
    fact line needs (a fact line is one line, not a history lecture).
    `backfill_candidates` uses `all_closes` (the full history) instead,
    precisely so an older, still-unrepaired break isn't lost when it
    isn't also the tail anymore."""
    by_entity: dict[tuple[str, int], LastClose] = {}
    for close in all_closes(conn, today):
        by_entity[(close.entity_table, close.entity_id)] = close  # last write wins -> latest period
    # Stable order matching the old behaviour: habits then allowances, by id
    # -- "habit" < "allowance" alphabetically is the wrong order, so this
    # sorts on an explicit table-order key rather than the table name itself.
    table_order = {"habit": 0, "allowance": 1}
    return sorted(by_entity.values(), key=lambda c: (table_order[c.entity_table], c.entity_id))
