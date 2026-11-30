"""Estimated 1-rep max -- display and trend only, never read by the
progression rule itself (ticket 108; LVTM-0033).

Epley: `e1rm = load * (1 + reps/30)`, accurate to roughly +/-5% in the
2-10 rep range -- rendered **only** for sets of 10 reps or fewer, and
always labelled an estimate. A PR is `max(fold)` over every live logged
set for an exercise, **never a stored high-water mark**:
[LVTM-0040](../docs/adr/0040-every-record-is-the-truth-of-the-log.md)
(which superseded LVTM-0027) keeps the old test, "derived from history
as it was believed at the time" -- a lift PR fails it outright, since voiding a set that never happened *should*
lower it, and no XP hangs on the number (the ticket's own argument,
verbatim). So there is no `best_e1rm` column anywhere, and
`exercise_pr_e1rm` below re-scans the live log on every call.

`epley_strength` is the same estimate, uncapped and exact, for one job only:
judging a **Gain** (ticket 147a, LVTM-0039, `core.training.gain`). It is never
rendered and never picks a load.
"""
from __future__ import annotations

import sqlite3
from fractions import Fraction


def _validate_set(load: int, reps: int) -> None:
    if isinstance(load, bool) or not isinstance(load, int) or load < 0:
        raise ValueError("load must be a non-negative int (LVTM-0007)")
    if isinstance(reps, bool) or not isinstance(reps, int) or reps < 0:
        raise ValueError("reps must be a non-negative int")


def epley_strength(load: int, reps: int) -> Fraction:
    """`load * (1 + reps/30)` as an exact fraction, with no rep cap: two sets
    only ever compare by this, so a rounding step must not decide a Gain."""
    _validate_set(load, reps)
    return Fraction(load * (30 + reps), 30)


def epley_e1rm(load: int, reps: int) -> int | None:
    """Epley estimated 1RM, rounded to the nearest scaled-int unit
    (LVTM-0007). Returns `None` for a set of more than 10 reps -- Epley's
    accuracy falls off past that range, so this is the single gate that
    hides it from display rather than rendering a number nobody should
    trust."""
    _validate_set(load, reps)
    if reps > 10:
        return None
    return round(load * (1 + reps / 30))


def exercise_pr_e1rm(conn: sqlite3.Connection, exercise_id: int) -> int | None:
    """The best (max) Epley e1RM across every live (non-voided) logged
    set ever recorded against `exercise_id`, in ANY session (open or
    finished -- e1RM is display/trend only, not gated to finished history
    the way `core.training.progression`'s rule is). `None` if nothing logged yet,
    or if every logged set was over 10 reps.

    A plain fold, computed fresh every call -- see this module's
    docstring for why no `best_e1rm` column exists to cache this in."""
    rows = conn.execute(
        "SELECT ls.reps AS reps, ls.load AS load "
        "FROM logged_set ls "
        "JOIN prescribed_set ps ON ps.id = ls.prescribed_set_id "
        "WHERE ps.exercise_id = ? AND ls.voided_at IS NULL",
        (exercise_id,),
    ).fetchall()

    best: int | None = None
    for row in rows:
        value = epley_e1rm(row["load"], row["reps"])
        if value is not None and (best is None or value > best):
            best = value
    return best
