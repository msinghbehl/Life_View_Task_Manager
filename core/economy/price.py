"""The one pricer, the Consistency factor, and the two streak-only
bonus/loss shares (ticket 26, ticket 59; LVTM-0013, LVTM-0014, LVTM-0026,
LVTM-0030).

⚠️ **There is no `ledger` table, and there must never be one.** Every XP
figure in this system -- `growth`, `forgone`, `lost`, `level` -- is folded
fresh from the domain logs on every read, at rates and weights looked up
*as of the date the thing being priced happened*. A builder who adds a
booked XP row back "for query speed" or "for an audit trail" reintroduces
the exact silent divergence between the streak fold and the XP fold this
phase exists to make impossible -- see `core.economy.fold`'s disagreement
test.

`price` is deliberately the *only* function that turns `(rate, weight,
Consistency)` into an XP amount. A realized earn (`core.economy.fold.growth`)
and its Forgone counterfactual (`core.economy.fold.forgone`) both call this
one function, differing only by the `met` argument -- LVTM-0013/LVTM-0026's
"one code path with a met/not-met branch", made a literal, inspectable
fact about this file rather than a discipline held by two call sites
that happen to agree. Both branches return the *same* magnitude for the
same `(entity, as_of_date, streak_entered)`: Forgone prices "what a
realized earn would have been worth", which is by definition the
identical `rate x weight x Consistency` lookup a realized earn uses. The
branch exists so that fact is visible in a diff, not so the two numbers
can differ.

⚠️ **`price` returns an exact `fractions.Fraction`, never an `int` or a
float** (LVTM-0030). `Consistency` is a 1%-per-streak-day compounding
factor, and `5 * 1.01` truncates to `5` under integer arithmetic -- the
first visible increment would not land until day 19, degrading a daily
1% curve into a step function. Every caller downstream of this module
(`core.economy.habit_units`, `core.economy.allowance_units`,
`core.economy.fold`, `core.economy.level`, `core.economy.explain`) must
keep summing `Fraction`s and round exactly once, at the one point a
figure is handed to a human or to a caller outside the economy package.
`round_xp` below is that one rounding boundary -- see its own docstring.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from fractions import Fraction

from core.economy.xp_rates import EconomyEntityKind, XpEvent, entity_weight_as_of, xp_rate_as_of

# LVTM-0013/09's own worked figures: "milestones and breaks share one
# shape -- a share of what the streak banked -- so both scale with
# weight automatically and neither needs a tuning number of its own."
# Fixed constants, not versioned rows: unlike `xp_rate`/`entity_weight`
# (which price *what happened*), these are percentages of an *already
# as-of-date-priced* banked total, so retuning `xp_rate`/`entity_weight`
# already protects history here; there is no separate "back then this
# share was different" fact these could ever need to recall.
MILESTONE_SHARE = Fraction(20, 100)
STREAK_BREAK_SHARE = Fraction(25, 100)

# LVTM-0030's re-pricing curve: a Streak raises the price of its own
# completions by 1% per day entered, capped at double. Fixed constants,
# not versioned rows, for the same reason `MILESTONE_SHARE`/
# `STREAK_BREAK_SHARE` are not -- see this module's docstring and
# LVTM-0030's "fixed constants, not a versioned table" for the
# independent argument (a curve change mid-Streak is not a blend, it is
# two economies in one Streak). Retuning either constant is an economy
# redesign, exactly like retuning `MILESTONE_SHARE`, and is accepted on
# the same terms: it knowingly re-prices history.
CONSISTENCY_RATE = Fraction(101, 100)
CONSISTENCY_CAP = Fraction(2, 1)

# LVTM-0034's re-pricing factor (ticket 109): a graded gym Session's
# `min(1, logged/prescribed)`, multiplied in beside Consistency. `1` is
# the default -- "no prescription exists" -- so every caller that never
# passes `completeness` (every non-Habit kind, and every Habit with no
# linked, graded Program) is priced byte-identically to before this
# ticket. Computed by `core.training.completeness.habit_day_completeness`,
# never here: this module only multiplies the number in, exactly as it
# does for Consistency -- see `price`'s own docstring.
FULL_COMPLETENESS = Fraction(1, 1)

# The map from an economy entity kind to the one `xp_rate` event that
# prices it. Deliberately excludes the fact that a Habit's required-
# completion pricing also multiplies by `required_completions(period)`
# (LVTM-0013) -- that multiplication is `core.economy.habit_units`'s job,
# one layer up; this map only says which *rate row* applies.
ENTITY_KIND_TO_EVENT: dict[EconomyEntityKind, XpEvent] = {
    EconomyEntityKind.HABIT: XpEvent.HABIT_COMPLETION,
    EconomyEntityKind.ALLOWANCE: XpEvent.ALLOWANCE_PERIOD_MET,
    EconomyEntityKind.GOAL: XpEvent.GOAL_ACHIEVED,
    EconomyEntityKind.TASK: XpEvent.TASK_COMPLETED,
}


def consistency(streak_entered: int) -> Fraction:
    """`min((101/100)^s, 2)` -- LVTM-0030's re-pricing factor, a pure
    function of the Streak a period's own fold had reached *before* that
    period (`streak_entered`, read at every call site as
    `streak_after[i-1]`, zero at `i = 0` -- never `streak_after[i]`, the
    Streak that period itself *reaches*: see `price`'s docstring and
    LVTM-0030's "it reads the Streak entered, not the Streak reached").

    `streak_entered = 0` -- day one of a fresh Streak, or any Goal/Task,
    which has none -- returns exactly `Fraction(1, 1)`, so day one prices
    at the unmodified `rate x weight`: this ticket's own title
    ("sustained consistency earns no more than day one"), made
    executable. The cap binds at `streak_entered = 70`
    (`1.01**70 > 2`) and never exceeds `Fraction(2, 1)` beyond it.

    Exact `Fraction` arithmetic throughout -- `1.01` is not exactly
    representable in binary floating point, and compounding that error
    for up to 70 steps would make the cap an approximation rather than
    exactly double.
    """
    if streak_entered < 0:
        raise ValueError(f"streak_entered must be non-negative, got {streak_entered}")
    return min(CONSISTENCY_RATE**streak_entered, CONSISTENCY_CAP)


def round_xp(amount: Fraction) -> int:
    """**The one rounding boundary in the whole economy** (LVTM-0030).

    Every amount upstream of this function -- `price`, `milestone_bonus`,
    `streak_break_loss`, `PricedEvent.xp`, and every running `banked`/
    summed total built from them in `core.economy.habit_units`,
    `core.economy.allowance_units`, `core.economy.fold` and
    `core.economy.level` -- stays an exact `Fraction` all the way
    through. Only a function about to hand a figure to a human or to a
    caller outside the economy package may call this: `growth`,
    `forgone`, `lost` (`core.economy.fold`), `level`/`xp_high_water`
    (`core.economy.level`), `ForgoneReason.xp`
    (`core.economy.explain`), and `apportion` (`core.economy.monthly`,
    ticket 124 -- it rounds a *set* of cells so they sum to one
    `round_xp`'d total) -- LVTM-0030's own named list of "the one
    point a figure is produced."

    Rounds to the nearest integer, ties to even -- Python's own `round()`
    applied directly to the exact `Fraction`, never to a float
    conversion of it. ⚠️ A consequence, not a bug: because every earlier
    step stayed exact and only this boundary rounds, two sub-window sums
    are not guaranteed to reconstruct a wider window's total to the last
    XP (LVTM-0030's own documented "the one consequence to know").
    """
    return round(amount)


def price(
    conn: sqlite3.Connection,
    entity_kind: EconomyEntityKind,
    entity_id: int,
    as_of_date: date,
    met: bool,
    streak_entered: int = 0,
    completeness: Fraction = FULL_COMPLETENESS,
) -> Fraction:
    """The price of ONE required completion for one commitment, as of
    `as_of_date` -- the base unit every fold in `core.economy.fold`
    multiplies up from.

    `met=True` is a realized earn; `met=False` is what that same unit
    would have been worth had it been met, i.e. its Forgone price. Both
    branches compute the identical `rate x weight x Consistency x
    Completeness` lookup -- see this module's docstring for why that
    symmetry is the whole point rather than an oversight, LVTM-0030 for
    why Consistency multiplies on *both* branches too (a Forgone unit is
    re-priced by exactly the factor its realized twin would have been),
    and LVTM-0034 for Completeness, which joins on the identical
    reasoning. Streak milestones (a bonus with no Forgone twin) and a
    streak break's loss share are priced separately, by
    `milestone_bonus`/`streak_break_loss` below -- neither is "one
    required completion", so neither belongs behind this signature.

    `streak_entered` defaults to `0` -- the correct value for a Goal or
    Task, which has no Streak at all (`core.economy.goal_task_units`
    never passes it), and for the first period of a fresh Habit/Allowance
    Streak. Every other caller must pass the Streak *entered*, never the
    Streak *reached*: see `consistency`'s docstring.

    `completeness` defaults to `FULL_COMPLETENESS` (`1`) -- "no
    prescription exists" (LVTM-0034): every Goal/Task/Allowance price,
    every non-Gym Habit, and every Habit day with no linked, graded
    Program all price byte-identically to before ticket 109. Only
    `core.economy.habit_units.fold_habit_economy` ever passes a value
    other than the default, computed by
    `core.training.completeness.habit_day_completeness` -- never
    recomputed here. ⚠️ Ticket 109's own split: a graded MET unit calls
    this function TWICE, once with `completeness=c` (the earned portion)
    and once with `completeness=(1 - c)` (what the untrained remainder
    would have been worth, Forgone) -- "finishing 12 of a prescribed 18
    sets multiplies the completion by 12/18 and Forgoes the rest"
    (LVTM-0034), both calls going through this identical multiplication
    rather than a second formula for the complement.

    Returns an exact `Fraction`, never a float or a pre-rounded int --
    see this module's docstring for why, and `round_xp` for the one place
    that exactness ends.
    """
    del met  # unused by design -- see this function's docstring: both
    # branches price identically, so the caller's own met/not-met choice
    # of whether to fold this magnitude into `growth` or `forgone` is
    # what the branch actually is, not a difference computed in here.
    if not (0 <= completeness <= 1):
        raise ValueError(f"completeness must be between 0 and 1, got {completeness!r}")
    event = ENTITY_KIND_TO_EVENT[entity_kind]
    rate = xp_rate_as_of(conn, event, as_of_date)
    weight = entity_weight_as_of(conn, entity_kind, entity_id, as_of_date)
    return rate * weight * consistency(streak_entered) * completeness


def milestone_bonus(banked_xp: Fraction) -> Fraction:
    """20% of the XP banked by a streak, awarded once at each shield
    milestone (10 / 25 / 50 / 100 / every 100 after -- the same
    thresholds `core.period_outcomes` shields on). A bonus with no
    Forgone twin (LVTM-0013): never breaking a streak has nothing to
    price a counterfactual against.

    `banked_xp` is always the caller's own as-of-date-priced sum, so
    retuning `xp_rate`/`entity_weight` already protects this bonus's
    history -- it needs no `effective_from` of its own.

    ⚠️ Under Consistency (LVTM-0030) `banked_xp` is itself inflated by up
    to 2x and is very rarely a whole number, so this returns an exact
    `Fraction`, never `int`: rounding this share before folding it back
    into `banked` (`core.economy.habit_units`/`core.economy.allowance_units`)
    would round the same money twice before the figure it ultimately
    belongs to (`growth`) is ever produced. `core.economy.price.round_xp`
    is the one place that rounds."""
    if banked_xp < 0:
        raise ValueError("banked_xp must be non-negative -- a milestone bonus over-primes 0")
    return MILESTONE_SHARE * banked_xp


# ⚠️ Mirrors `core.period_outcomes`'s private `_SHIELD_BASE_MILESTONES` /
# `_SHIELD_MILESTONE_STEP` byte-for-byte. Not imported from there: those
# names are leading-underscore internals of a phase-3 file this phase is
# forbidden from editing, and a milestone *XP bonus* is a phase-5 concept
# `core.period_outcomes` has no reason to know about. `tests/
# test_economy_price.py` asserts the two constant sets stay equal, as the
# structural safety net a literal import can't give here -- if a future
# change to either file drifts, that test fails loudly instead of the
# milestone bonus silently firing at the wrong streak length.
_MILESTONE_BASE_THRESHOLDS = (10, 25, 50, 100)
_MILESTONE_STEP = 100


def is_milestone_streak(streak: int) -> bool:
    """Whether `streak` is one of the shield-earning milestones (10 / 25
    / 50 / 100, and every 100 after) -- the same lengths a milestone XP
    bonus is awarded at."""
    if streak in _MILESTONE_BASE_THRESHOLDS:
        return True
    return streak > _MILESTONE_BASE_THRESHOLDS[-1] and streak % _MILESTONE_STEP == 0


def streak_break_loss(banked_xp: Fraction) -> Fraction:
    """25% of the XP banked by a streak, charged once when that streak
    breaks (a `FAILED` period with no shield to spend) -- LVTM-0014's
    "destruction of accumulated state", priced as a share of what was
    actually earned while banking it, so it scales with weight -- and
    now Consistency -- for free. Returned as a **positive** `Fraction`
    magnitude, exact and unrounded for the same reason `milestone_bonus`
    is (see its docstring); `core.economy.fold.lost` negates and rounds
    it when folding it into `Σ Δ<0`."""
    if banked_xp < 0:
        raise ValueError("banked_xp must be non-negative -- nothing destroys a negative streak")
    return STREAK_BREAK_SHARE * banked_xp
