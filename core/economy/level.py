"""The Level -- LVTM-0012's sole unwindowed figure -- and the stored
`xp_high_water` peak behind it (ticket 26; LVTM-0027).

`level = min(100, floor(sqrt(Σ Δ>0) / A))`, folding **positive** deltas
only, all time (never net of losses -- see `core.economy.fold.growth`'s
docstring for why Growth and Level read the same log two different
ways). `A = 25` is 09's own worked constant, kept here as a named,
clearly-tunable placeholder -- the ticket is explicit that the *shape* of
the curve is this phase's job and the *value* of `A` is not.

⚠️ **`xp_high_water` is one of exactly three stored numbers in the whole
economy** (LVTM-0027) -- the peak of all-time `Σ Δ>0`, never the fold
itself. It is moved by exactly two functions, mirroring
`core.habit_log._advance_best_streak`/`_apply_correction_best_streak`
(and `core.allowance_log`'s identical pair) unchanged:

    advance_xp_high_water          max(stored, fresh) -- held, never lowered
    apply_correction_xp_high_water fresh, outright -- may FALL

⚠️ **Partial limitation, fixed for reads, still open for the stored
column itself.** Phase 3 wired `_advance_best_streak`/
`_apply_correction_best_streak` *inside* `core.habits`/`core.habit_log`'s
own write functions, because it owned those files. This phase's global
`xp_high_water` depends on *every* entity kind's writes (Habit
Completions/Pauses, Allowance Entries/Pauses, Goal `mark_achieved`/
`mark_missed`, Task `complete_task`) -- across four modules this phase is
explicitly forbidden from editing (only `core/items.py` was flagged for a
narrow, additive touch). There is therefore **no automatic call site**
yet that invokes `advance_xp_high_water`/`apply_correction_xp_high_water`
after a real domain write, the way `log_completion` automatically calls
`_advance_best_streak`.

Left as originally shipped, that gap would mean `level()` silently reads
0 forever on every install until a future phase remembers to wire this
up -- not a narrow edge case but the default, permanent behaviour of the
whole feature. `level()` below closes that specific gap by self-healing
at read time (`max(stored, fresh fold)`, `core.habit_log.best_streak`'s
own pattern), so it needs no write-time hook to be correct. What
self-healing does NOT fix: `xp_high_water` the *stored column* can still
sit stale-high after a Correction that nobody's re-fold has caught up to
yet (`max()` can raise a stale value back up, never lower one) -- closing
that narrower case is still real work for a future orchestration layer
(phase 6's API/bot handlers, which sit above every entity module and are
the natural place to call the correction path after `correct_schedule`/
`correct_bound`/`void_*`). Get the *routing rule* right once here (this
module's whole job); a later phase supplies those remaining call sites.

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
    """`Σ Δ>0`, all time -- every realized-earn event ever priced,
    completely ignoring `lost`'s negative deltas (they are excluded, not
    netted -- Level cannot fall from a loss, only hold or rise, and a
    Correction is the sole exception, handled by the caller choosing
    which of the two functions below to call).

    Returns the exact `Fraction` sum (LVTM-0030: Consistency makes every
    `PricedEvent.xp` an exact, usually non-integer, `Fraction`). Callers
    round once, via `core.economy.price.round_xp`, at the point they
    produce `level` or write `xp_high_water` -- never here."""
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


def xp_high_water(conn: sqlite3.Connection) -> int:
    """The stored peak -- LVTM-0027's third and last high-water mark."""
    row = conn.execute("SELECT xp_high_water FROM economy_state WHERE id = 1").fetchone()
    if row is None:  # pragma: no cover - defensive; migration always seeds this row
        raise RuntimeError("economy_state row is missing -- have migrations been run?")
    return int(row["xp_high_water"])


def level(conn: sqlite3.Connection, today: date) -> int:
    """The Level -- self-healing `max(stored, fresh)`, exactly mirroring
    `core.habit_log.best_streak`'s shape, and for the same reason: with
    no write-time hook yet wired into any domain write path (see module
    docstring), a bare read of the stored column alone would silently
    return 0 forever on every install until a future phase adds that
    wiring. Folding fresh at every read closes that gap now, at the cost
    of one full-database walk per call -- the same trade `best_streak`
    already makes. `advance_xp_high_water`/`apply_correction_xp_high_water`
    remain useful as a write-time cache-refresh once wired, but `level()`
    itself must never depend on that wiring existing.

    `fresh` is rounded once, via `round_xp`, from the exact `Fraction`
    `_all_time_positive_xp` returns -- the point this figure is produced
    (LVTM-0030)."""
    stored = xp_high_water(conn)
    fresh = round_xp(_all_time_positive_xp(conn, today))
    return level_curve_floor(max(stored, fresh))


def _set_xp_high_water(conn: sqlite3.Connection, value: int) -> None:
    conn.execute("UPDATE economy_state SET xp_high_water = ? WHERE id = 1", (value,))
    conn.commit()


def advance_xp_high_water(conn: sqlite3.Connection, today: date) -> None:
    """`max(stored, fresh)` -- the ordinary-progress and Backfill path
    (LVTM-0025/LVTM-0027): `xp_high_water` may rise, never falls. Call
    after any ordinary write that could only ever add XP (a Habit
    Completion, an Allowance Entry, a Goal `mark_achieved`, a Task
    `complete_task`) or a Backfill of any of those.

    `fresh` is rounded once (`round_xp`) before comparison -- the stored
    column is an `int`, and `max(int, Fraction)` would compare correctly
    but write an un-rounded `Fraction` back into an `INTEGER` column."""
    stored = xp_high_water(conn)
    fresh = round_xp(_all_time_positive_xp(conn, today))
    new_value = max(stored, fresh)
    if new_value != stored:
        _set_xp_high_water(conn, new_value)


def apply_correction_xp_high_water(conn: sqlite3.Connection, today: date) -> None:
    """The pure re-fold -- `xp_high_water` is overwritten outright and
    MAY FALL (LVTM-0025/LVTM-0027). Call after any Correction-shaped
    write: `correct_schedule`, `correct_bound`, or a void of a
    Completion/Entry/Pause that had been propping up the historical
    peak. ⚠️ Getting this routing right the first time matters --
    phase 3's own `best_streak` shipped with exactly this bug and needed
    a second pass; every void/correction path must route here, never
    through `advance_xp_high_water`.

    Rounded once (`round_xp`) before the overwrite, for the same reason
    `advance_xp_high_water` rounds before its comparison."""
    fresh = round_xp(_all_time_positive_xp(conn, today))
    _set_xp_high_water(conn, fresh)
