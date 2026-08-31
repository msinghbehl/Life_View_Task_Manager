"""The one pricer, and the two streak-only bonus/loss shares (ticket 26;
LVTM-0013, LVTM-0014, LVTM-0026).

⚠️ **There is no `ledger` table, and there must never be one.** Every XP
figure in this system -- `growth`, `forgone`, `lost`, `level` -- is folded
fresh from the domain logs on every read, at rates and weights looked up
*as of the date the thing being priced happened*. A builder who adds a
booked XP row back "for query speed" or "for an audit trail" reintroduces
the exact silent divergence between the streak fold and the XP fold this
phase exists to make impossible -- see `core.economy_fold`'s disagreement
test.

`price` is deliberately the *only* function that turns `(rate, weight)`
into an XP amount. A realized earn (`core.economy_fold.growth`) and its
Forgone counterfactual (`core.economy_fold.forgone`) both call this one
function, differing only by the `met` argument -- LVTM-0013/LVTM-0026's
"one code path with a met/not-met branch", made a literal, inspectable
fact about this file rather than a discipline held by two call sites
that happen to agree. Both branches return the *same* magnitude for the
same `(entity, as_of_date)`: Forgone prices "what a realized earn would
have been worth", which is by definition the identical rate x weight
lookup a realized earn uses. The branch exists so that fact is visible in
a diff, not so the two numbers can differ.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from fractions import Fraction

from core.xp_rates import EconomyEntityKind, XpEvent, entity_weight_as_of, xp_rate_as_of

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

# The map from an economy entity kind to the one `xp_rate` event that
# prices it. Deliberately excludes the fact that a Habit's required-
# completion pricing also multiplies by `required_completions(period)`
# (LVTM-0013) -- that multiplication is `core.economy_habit_units`'s job,
# one layer up; this map only says which *rate row* applies.
ENTITY_KIND_TO_EVENT: dict[EconomyEntityKind, XpEvent] = {
    EconomyEntityKind.HABIT: XpEvent.HABIT_COMPLETION,
    EconomyEntityKind.ALLOWANCE: XpEvent.ALLOWANCE_PERIOD_MET,
    EconomyEntityKind.GOAL: XpEvent.GOAL_ACHIEVED,
    EconomyEntityKind.TASK: XpEvent.TASK_COMPLETED,
}


def price(
    conn: sqlite3.Connection,
    entity_kind: EconomyEntityKind,
    entity_id: int,
    as_of_date: date,
    met: bool,
) -> int:
    """The price of ONE required completion for one commitment, as of
    `as_of_date` -- the base unit every fold in `core.economy_fold`
    multiplies up from.

    `met=True` is a realized earn; `met=False` is what that same unit
    would have been worth had it been met, i.e. its Forgone price. Both
    branches compute the identical `rate x weight` lookup -- see this
    module's docstring for why that symmetry is the whole point rather
    than an oversight. Streak milestones (a bonus with no Forgone twin)
    and a streak break's loss share are priced separately, by
    `milestone_bonus`/`streak_break_loss` below -- neither is "one
    required completion", so neither belongs behind this signature.
    """
    del met  # unused by design -- see this function's docstring: both
    # branches price identically, so the caller's own met/not-met choice
    # of whether to fold this magnitude into `growth` or `forgone` is
    # what the branch actually is, not a difference computed in here.
    event = ENTITY_KIND_TO_EVENT[entity_kind]
    rate = xp_rate_as_of(conn, event, as_of_date)
    weight = entity_weight_as_of(conn, entity_kind, entity_id, as_of_date)
    return rate * weight


def milestone_bonus(banked_xp: int) -> int:
    """20% of the XP banked by a streak, awarded once at each shield
    milestone (10 / 25 / 50 / 100 / every 100 after -- the same
    thresholds `core.period_outcomes` shields on). A bonus with no
    Forgone twin (LVTM-0013): never breaking a streak has nothing to
    price a counterfactual against.

    `banked_xp` is always the caller's own as-of-date-priced sum, so
    retuning `xp_rate`/`entity_weight` already protects this bonus's
    history -- it needs no `effective_from` of its own."""
    if banked_xp < 0:
        raise ValueError("banked_xp must be non-negative -- a milestone bonus over-primes 0")
    return int(MILESTONE_SHARE * banked_xp)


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


def streak_break_loss(banked_xp: int) -> int:
    """25% of the XP banked by a streak, charged once when that streak
    breaks (a `FAILED` period with no shield to spend) -- LVTM-0014's
    "destruction of accumulated state", priced as a share of what was
    actually earned while banking it, so it scales with weight for
    free. Returned as a **positive** magnitude; `core.economy_fold.lost`
    negates it when folding it into `Σ Δ<0`."""
    if banked_xp < 0:
        raise ValueError("banked_xp must be non-negative -- nothing destroys a negative streak")
    return int(STREAK_BREAK_SHARE * banked_xp)
