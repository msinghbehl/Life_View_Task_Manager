"""The Level -- LVTM-0012's sole unwindowed figure (ticket 26).

`level = min(100, floor(sqrt(Σ Δ>0) / A))`, folding **positive** deltas
only, all time (never net of losses -- see `core.economy.fold.growth`'s
docstring for why Growth and Level read the same log two different
ways). `A = 25` is 09's own worked constant, kept here as a named,
clearly-tunable placeholder -- the ticket is explicit that the *shape* of
the curve is this phase's job and the *value* of `A` is not.

⚠️ **The Level is the fold, with no stored peak behind it** (LVTM-0040,
superseding LVTM-0027). It is read fresh from the log as it stands now,
so a late Entry, a void or a Correction moves it whichever way the truth
goes, an open period's figure included. What still holds is LVTM-0012's
other half: only *earns* are summed, so a loss (a missed gym day, a
Breach, a lost streak) never lowers it -- it falls only when the log
changes to say an earn never happened. `economy_state.xp_high_water` the
column is dead and never read or written.

⚠️ No wall-clock calls anywhere in this module -- every function that
needs "today" takes it as an explicit parameter.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from fractions import Fraction
from math import isqrt

from core.economy.fold import _fold_everything
from core.economy.price import round_xp

# 09's own worked constant -- a placeholder value, not a decision this
# phase owns. The curve *shape* (quadratic, 100 levels) is fixed here;
# retuning `A` moves everyone's level and should happen approximately
# never once real history exists (LVTM-0012).
LEVEL_CURVE_A = 25
MAX_LEVEL = 100


def _all_time_positive_xp(conn: sqlite3.Connection, today: date) -> Fraction:
    """`Σ Δ>0`, all time -- every realized-earn event in the log as it
    stands now, completely ignoring `lost`'s negative deltas (they are
    excluded, not netted: a loss never lowers the Level).

    Returns the exact `Fraction` sum (LVTM-0030: Consistency makes every
    `PricedEvent.xp` an exact, usually non-integer, `Fraction`). The
    caller rounds once, via `core.economy.price.round_xp`, at the point
    it produces `level` -- never here."""
    events = _fold_everything(conn, today)
    return sum((e.xp for e in events.earned), Fraction(0))


def level_curve_floor(xp: int) -> int:
    """`min(100, largest n such that A*n^2 <= xp)` -- the quadratic
    curve read the other way around (cumulative XP for level `n` is
    `A*n^2`, so the level for a given XP total is `floor(sqrt(xp/A))`).

    Computed with exact integer arithmetic throughout -- an
    `isqrt`-based guess, nudged to the exact boundary by direct `n^2*A
    <= xp` comparisons -- rather than `floor(sqrt(xp)/A)` or
    `floor(sqrt(xp/A))` via float division, either of which can round
    the wrong way exactly at a level boundary. No float ever appears in
    this computation (LVTM-0007's "never a float" rule, extended to
    every derived quantity this system treats as authoritative)."""
    if xp < 0:
        raise ValueError("xp must be non-negative")
    n = isqrt(xp // LEVEL_CURVE_A)
    while (n + 1) ** 2 * LEVEL_CURVE_A <= xp:
        n += 1
    while n > 0 and n**2 * LEVEL_CURVE_A > xp:
        n -= 1
    return min(MAX_LEVEL, n)


def level(conn: sqlite3.Connection, today: date) -> int:
    """The Level: the curve of the pure positive-earn fold, read fresh
    (LVTM-0040). The exact `Fraction` sum is rounded once, via
    `round_xp`, at the point this figure is produced (LVTM-0030)."""
    return level_curve_floor(round_xp(_all_time_positive_xp(conn, today)))
