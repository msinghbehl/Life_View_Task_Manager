"""A single Allowance's economy fold -- earned, Forgone and
streak-break-loss events (ticket 26), each unit re-priced by Consistency
(ticket 59; LVTM-0030).

An Allowance's period **is** its required unit already -- a daily Cap
closes 30 periods a month and a monthly Cap closes one, but there is only
one way to express a given Allowance, so there is no weekday-set-vs-
N-per-week ambiguity here (LVTM-0013: "Allowances need no equivalent
repair"). Pricing is therefore the direct case: one period verdict is one
required completion.

⚠️ **`price(...)` below is always passed `streak_entered`, the Streak
`fold.streak_after` had reached *before* the period being priced** --
`fold.streak_after[i - 1]`, zero at `i = 0` -- never `fold.streak_after[i]`,
which `is_milestone_streak` still reads (LVTM-0030: the Streak *reached*
prices a milestone, the Streak *entered* prices a unit -- two readings of
one tuple, both correct). `banked` and every amount it accumulates stay
exact `fractions.Fraction`s throughout; nothing here rounds (see
`core.economy_price.round_xp`).

⚠️ **Mirrors `core.allowance_log.period_outcomes_for`'s period-walking
loop**, for the identical reason `core.economy_habit_units` mirrors
`core.habit_log`'s: this file cannot edit a phase-3/4 file, and that
function returns a bare `list[RawOutcome]` with no period dates attached.
The outcome-determination itself (bound lookups, blending, pauses) is
never re-derived here -- only the period boundaries are reconstructed,
using the exact same public primitives, and a defensive length-assertion
in `fold_allowance_economy` catches any drift immediately.

⚠️ No wall-clock calls anywhere in this module.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction

from core.allowance_log import period_outcomes_for
from core.week_start import is_clipped, week_period_for
from core.allowances import (
    AllowancePeriod,
    bound_versions_for,
    get_allowance_or_raise,
)
from core.economy_events import PricedEvent
from core.economy_price import (
    is_milestone_streak,
    milestone_bonus,
    price,
    streak_break_loss,
)
from core.period_outcomes import FoldedOutcome, fold_period_outcomes
from core.periods import (
    Period,
    calendar_day_period,
    calendar_month_period,
    calendar_week_period,
)
from core.xp_rates import EconomyEntityKind

_KIND = EconomyEntityKind.ALLOWANCE


@dataclass(frozen=True)
class AllowanceEconomyFold:
    earned: tuple[PricedEvent, ...]
    forgone: tuple[PricedEvent, ...]
    breaks: tuple[PricedEvent, ...]


def _period_for(conn: sqlite3.Connection, allowance: sqlite3.Row, d: date) -> Period:
    """Trivial calendar-kind dispatch, not "period-walking logic" --
    reimplemented rather than importing `core.allowance_log`'s private
    `_period_for` of the same shape, since reaching into another
    module's leading-underscore name is worse than six lines of pure
    calendar arithmetic with zero domain judgment in it.

    ⚠️ **That premise expired in ticket 122.** The WEEK branch now reads
    a versioned boundary (`core.week_start`), which is domain judgment,
    not arithmetic — so all three copies delegate to the one resolver.
    Three copies of a boundary rule is how two surfaces come to disagree
    about which week it is."""
    kind = AllowancePeriod(allowance["period"])
    if kind is AllowancePeriod.DAY:
        return calendar_day_period(d)
    if kind is AllowancePeriod.WEEK:
        return week_period_for(conn, d)
    return calendar_month_period(d)


def _allowance_period_grid(
    conn: sqlite3.Connection, allowance_id: int, as_of_date: date
) -> list[Period]:
    """Every closed period's boundary, oldest first, mirroring
    `core.allowance_log.period_outcomes_for`'s own walk -- including its
    `archived_from` early-break, so the two sequences never disagree on
    where an archived Allowance's history stops."""
    allowance = get_allowance_or_raise(conn, allowance_id)
    bound_versions = bound_versions_for(conn, allowance_id)
    creation_date = min(date.fromisoformat(v["effective_from"]) for v in bound_versions)
    archived_from = (
        date.fromisoformat(allowance["archived_from"]) if allowance["archived_from"] else None
    )

    periods: list[Period] = []
    period = _period_for(conn, allowance, creation_date)
    while period.end < as_of_date:
        if archived_from is not None and period.start >= archived_from:
            break
        # ⚠️ Ticket 122. A period CLIPPED by a week-start change is not a
        # week and must not be judged as one. Freezing it does not help:
        # LVTM-0024's "met wins over paused" means a Cap with nothing
        # logged closes MET regardless, so a one-day remnant would book
        # a free week and inflate the streak. The honest answer is no
        # verdict at all -- the days belong to no judgeable period.
        if is_clipped(allowance, period):
            period = _period_for(conn, allowance, period.end + timedelta(days=1))
            continue
        periods.append(period)
        period = _period_for(conn, allowance, period.end + timedelta(days=1))
    return periods


def fold_allowance_economy(
    conn: sqlite3.Connection, allowance_id: int, as_of_date: date
) -> AllowanceEconomyFold:
    """The full economy fold for one Allowance, up to (but never
    including) `as_of_date`'s own still-open period."""
    periods = _allowance_period_grid(conn, allowance_id, as_of_date)
    raw_outcomes = period_outcomes_for(conn, allowance_id, as_of_date)
    if len(periods) != len(raw_outcomes):  # pragma: no cover - drift guard, see module docstring
        raise RuntimeError(
            f"allowance {allowance_id}: economy period grid ({len(periods)}) disagrees "
            f"with core.allowance_log.period_outcomes_for ({len(raw_outcomes)}) -- the "
            "streak fold and the XP fold have drifted apart"
        )
    fold = fold_period_outcomes(raw_outcomes)

    earned: list[PricedEvent] = []
    forgone: list[PricedEvent] = []
    breaks: list[PricedEvent] = []
    banked = Fraction(0)

    for i, (period, outcome) in enumerate(zip(periods, fold.outcomes)):
        if outcome is FoldedOutcome.PAUSED:
            continue
        # LVTM-0030: the Streak *entered*, strictly before this period.
        streak_entered = fold.streak_after[i - 1] if i > 0 else 0
        streak_after = fold.streak_after[i]
        if outcome is FoldedOutcome.MET:
            amount = price(conn, _KIND, allowance_id, period.end, True, streak_entered)
            earned.append(PricedEvent(_KIND, allowance_id, period.end, amount))
            banked += amount
            if is_milestone_streak(streak_after):
                bonus = milestone_bonus(banked)
                if bonus > 0:
                    earned.append(PricedEvent(_KIND, allowance_id, period.end, bonus))
                    banked += bonus
        elif outcome is FoldedOutcome.SHIELDED:
            pass  # spent shield: costs nothing in either fold (LVTM-0014)
        else:  # FAILED
            amount = price(conn, _KIND, allowance_id, period.end, False, streak_entered)
            forgone.append(PricedEvent(_KIND, allowance_id, period.end, amount))
            loss = streak_break_loss(banked)
            if loss > 0:
                breaks.append(PricedEvent(_KIND, allowance_id, period.end, loss))
            banked = Fraction(0)

    return AllowanceEconomyFold(earned=tuple(earned), forgone=tuple(forgone), breaks=tuple(breaks))
