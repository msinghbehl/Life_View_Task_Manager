"""`growth`, `forgone` and `lost` -- three of LVTM-0012's four windowed
figures, folded fresh from the domain logs on every read (ticket 26;
LVTM-0012, LVTM-0014, LVTM-0026). `level`/`xp_high_water` -- the fourth,
deliberately unwindowed figure -- live in `core.economy.level`.

⚠️ **There is no `ledger` table.** This module iterates every Habit,
Allowance, dated Goal and dated Task the database has ever held --
including soft-deleted ones, since a Completion that already happened
must keep contributing to a past window's `growth` even after the Habit
it belonged to is later archived (LVTM-0002's soft-delete promise: the
row is never gone, only hidden from *current* pickers) -- and calls each
entity's own economy fold (`core.economy.habit_units`,
`core.economy.allowance_units`, `core.economy.goal_task_units`), which in
turn calls the ONE pricer (`core.economy.price.price`). Nothing here is
cached or stored; the whole walk repeats on every call, exactly the cost
`core.habit_log`'s streak fold already accepted and LVTM-0026 explicitly
re-endorses for XP.

⚠️ **No lifetime total is computable from any public function here.**
`growth`/`forgone`/`lost` all *require* `since`/`until`/`today` -- there
is no default that silently widens to all-time, unlike `core.economy.level`'s
`level`/`xp_high_water`, LVTM-0012's one named exception.

⚠️ No wall-clock calls anywhere in this module -- `today` is always an
explicit parameter, never `date.today()`. It is required (not merely a
window bound) because folding a Habit/Allowance period needs to know how
far real history has actually run -- a `until` in the future must never
fabricate outcomes for periods that have not happened yet.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction

from core.economy.allowance_units import fold_allowance_economy
from core.economy.events import PricedEvent
from core.economy.goal_task_units import fold_goal_economy, fold_task_economy
from core.economy.habit_units import fold_habit_economy
from core.economy.price import round_xp
from core.liveness import in_force_on
from core.economy.xp_rates import EconomyEntityKind


def _validate_window(since: date, until: date, today: date) -> None:
    if since > until:
        raise ValueError("since must not be after until")
    if until > today:
        raise ValueError(
            "until must not be after today -- a windowed economy report about "
            "the future is nonsensical"
        )


def _all_habit_ids(conn: sqlite3.Connection) -> list[int]:
    return [r["id"] for r in conn.execute("SELECT id FROM habit ORDER BY id").fetchall()]


def _all_allowance_ids(conn: sqlite3.Connection) -> list[int]:
    return [r["id"] for r in conn.execute("SELECT id FROM allowance ORDER BY id").fetchall()]


def _all_dated_goal_ids(conn: sqlite3.Connection) -> list[int]:
    return [
        r["id"]
        for r in conn.execute("SELECT id FROM goal WHERE kind = 'dated' ORDER BY id").fetchall()
    ]


def _all_dated_task_ids(conn: sqlite3.Connection) -> list[int]:
    """Every Task id that has *ever* had a due date recorded
    (`core.task_due_dates`), not merely one whose live `item.due_date`
    is currently non-NULL (LVTM-0024): a due date cleared after the Task
    went overdue must not drop out of this walk and silently lose its
    already-locked-in Forgone unit -- the same closed-period-erasure bug
    a plain `WHERE due_date IS NOT NULL` reproduces via clearing rather
    than re-dating."""
    from core.task_due_dates import all_item_ids_with_any_due_date_version

    ever_dated_ids = all_item_ids_with_any_due_date_version(conn)
    if not ever_dated_ids:
        return []
    placeholders = ",".join("?" * len(ever_dated_ids))
    return [
        r["id"]
        for r in conn.execute(
            f"SELECT id FROM item WHERE kind = 'Task' AND id IN ({placeholders}) ORDER BY id",
            ever_dated_ids,
        ).fetchall()
    ]


@dataclass(frozen=True)
class _AllEvents:
    earned: tuple[PricedEvent, ...]
    forgone: tuple[PricedEvent, ...]
    breaks: tuple[PricedEvent, ...]


# Mapping from EconomyEntityKind to the base table name (ticket 35).
_TABLE_FOR = {
    EconomyEntityKind.HABIT: "habit",
    EconomyEntityKind.ALLOWANCE: "allowance",
    EconomyEntityKind.GOAL: "goal",
    EconomyEntityKind.TASK: "item",
}


def _fold_everything(conn: sqlite3.Connection, today: date) -> _AllEvents:
    """Every priced event in the whole database, up to `today` -- the
    one full walk `growth`/`forgone`/`lost`/`core.economy.area.area_share`/
    `core.economy.monthly.monthly_by_area` all filter differently. Exposed with a leading underscore rather than
    hidden inside this module entirely, mirroring
    `core.habit_log`/`core.habits`'s own established cross-module
    private-helper convention (e.g. `_apply_correction_best_streak`) --
    `core.economy.area` needs the identical walk and must not repeat it."""
    period_fold_horizon = today + timedelta(days=1)

    earned: list[PricedEvent] = []
    forgone: list[PricedEvent] = []
    breaks: list[PricedEvent] = []

    for habit_id in _all_habit_ids(conn):
        habit_fold = fold_habit_economy(conn, habit_id, period_fold_horizon)
        earned.extend(habit_fold.earned)
        forgone.extend(habit_fold.forgone)
        breaks.extend(habit_fold.breaks)

    for allowance_id in _all_allowance_ids(conn):
        allowance_fold = fold_allowance_economy(conn, allowance_id, period_fold_horizon)
        earned.extend(allowance_fold.earned)
        forgone.extend(allowance_fold.forgone)
        breaks.extend(allowance_fold.breaks)

    for goal_id in _all_dated_goal_ids(conn):
        g = fold_goal_economy(conn, goal_id)
        earned.extend(g.earned)
        forgone.extend(g.forgone)

    for item_id in _all_dated_task_ids(conn):
        t = fold_task_economy(conn, item_id, today)
        earned.extend(t.earned)
        forgone.extend(t.forgone)

    # Filter all events by liveness: keep only events from entities that
    # are in force on the event's date (ticket 35). Do NOT drop entities
    # from the walk — keep history of deleted commitments, but stop
    # counting them after their deletion date.
    def _in_force(e: PricedEvent) -> bool:
        return in_force_on(conn, _TABLE_FOR[e.entity_kind], e.entity_id, e.on)

    earned = [e for e in earned if _in_force(e)]
    forgone = [f for f in forgone if _in_force(f)]
    breaks = [b for b in breaks if _in_force(b)]

    # ⚠️ A period that CLOSES today has not finished yet, and must not be
    # priced as a failure. `period_fold_horizon` is `today + 1` so that a
    # commitment met today earns immediately -- which is right, because a
    # met period's verdict can no longer change -- but the same horizon
    # was also judging every *unmet* period ending today as FAILED and
    # charging a streak-break loss for it.
    #
    # Found in use: five daily Habits completed on 09-07 showed
    # `lost = -18 XP` on 09-08, mid-morning, for the day the user still
    # had ahead of them. As of 09-07 the same fold returned 0.
    #
    # This is ticket 37's open-period problem in the economy, where it
    # costs XP rather than merely reading oddly. The asymmetry is the
    # point: an earn today is settled (you did it), a loss today is not
    # (you still might).
    def _has_closed(event: PricedEvent) -> bool:
        return event.on < today

    return _AllEvents(
        earned=tuple(earned),
        forgone=tuple(f for f in forgone if _has_closed(f)),
        breaks=tuple(b for b in breaks if _has_closed(b)),
    )


def growth(conn: sqlite3.Connection, since: date, until: date, today: date) -> int:
    """`Σ xp_delta` (net of losses) dated within `[since, until]` --
    LVTM-0012's headline figure: `growth(a,b) = Σ xp_delta WHERE ts
    BETWEEN a AND b`, which is *every* delta, not only the positive
    ones. `lost` (below) reports the negative subset of this same total
    as its own breakdown -- "the two side by side and never
    double-counted" (CONTEXT.md "Forgone") means one *failure* is never
    booked as both a Lost break and a Forgone miss, never that `growth`
    and `lost` must not overlap; `lost` is deliberately a component of
    `growth`, not a disjoint figure. `level` (`core.economy.level`) is
    the one figure that sums *positive* deltas only, all time -- see
    that module for why the two must not be confused. Always windowed;
    there is no all-time default here (all-time is just the window
    whose `since` predates every row).

    ⚠️ Every `PricedEvent.xp` summed here is an exact `fractions.Fraction`
    (LVTM-0030: Consistency). `earned_total`/`loss_total` stay exact and
    are netted *before* the one rounding boundary (`round_xp`) in this
    function -- rounding the two sums separately first would round the
    same window's figure twice."""
    _validate_window(since, until, today)
    events = _fold_everything(conn, today)
    earned_total = sum((e.xp for e in events.earned if since <= e.on <= until), Fraction(0))
    loss_total = sum((b.xp for b in events.breaks if since <= b.on <= until), Fraction(0))
    return round_xp(earned_total - loss_total)


def forgone_events(
    conn: sqlite3.Connection, since: date, until: date, today: date
) -> tuple[PricedEvent, ...]:
    """Every priced Forgone unit dated within `[since, until]` -- the
    individual events `forgone` below sums.

    ⚠️ Exists so a breakdown of the Forgone figure can never disagree
    with the figure itself: `forgone` is *defined* as the sum of this,
    rather than the two walking the fold separately and being trusted to
    agree. A read-side explanation that re-derived its own event list
    would be a second implementation of the same rule, and this project
    has already been bitten three times by exactly that shape (ticket
    72's two scaling conventions, 73's invalidation key, 66's state
    names). Naming which slot each unit came from is
    `core.economy.explain`'s job, not this module's.
    """
    _validate_window(since, until, today)
    events = _fold_everything(conn, today)
    return tuple(e for e in events.forgone if since <= e.on <= until)


def forgone(conn: sqlite3.Connection, since: date, until: date, today: date) -> int:
    """`Σ` of the counterfactual price of every required-but-unmet slot
    dated within `[since, until]`, across Habits, Allowances, and dated
    Goals/Tasks that failed or missed -- priced by the identical
    `core.economy.price.price(met=False)` path a realized earn uses.

    Sums the exact `Fraction` events and rounds once, at `round_xp`."""
    total = sum((e.xp for e in forgone_events(conn, since, until, today)), Fraction(0))
    return round_xp(total)


def lost(conn: sqlite3.Connection, since: date, until: date, today: date) -> int:
    """`Σ Δ<0` within `[since, until]` -- returned as a **non-positive**
    integer, matching LVTM-0012's `lost(a,b) = Σ xp_delta WHERE
    xp_delta < 0`. Only Habits and Allowances ever contribute (only
    streak-bearing things accumulate anything a break can destroy,
    LVTM-0014); Goals and Tasks never appear here regardless of outcome.

    The underlying break magnitudes are non-negative exact `Fraction`s;
    they are summed exactly and rounded once (`round_xp`) before the
    negation that makes this figure non-positive."""
    _validate_window(since, until, today)
    events = _fold_everything(conn, today)
    total = sum((e.xp for e in events.breaks if since <= e.on <= until), Fraction(0))
    return -round_xp(total)
