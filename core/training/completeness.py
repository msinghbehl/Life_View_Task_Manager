"""`Completeness` -- LVTM-0034's re-pricing factor for a graded gym
Session (ticket 109), the single primitive both `core.economy.habit_units`
(pricing) and `core.economy.heatmap` (the Mark) call, so the two can never
disagree about how satisfied one day's Session was (LVTM-0022).

```
Completeness(habit_id, day)
    = 1                                   no Program links this Habit, or
                                           `day` predates the Program
    = min(1, logged_sets / prescribed_sets)   a Session exists for `day`,
                                           read from its FROZEN
                                           `prescribed_set` rows (LVTM-0032)
    = 0                                   no Session exists for `day` and
                                           the Program was ACTIVE that day
```

Ticket 177 (LVTM-0043): a Session with cardio adds one unit per frozen
`prescribed_bout`, so it grades `(min(logged_sets, prescribed_sets) + bout
units) / (prescribed_sets + prescribed Bouts)`, each Bout unit capped at 1
(`core.training.cardio_completeness`). Both caps hold: extra sets never buy a
missed ride, and a long ride never buys missed sets. A Session with no `prescribed_bout`
takes the strength branch unchanged, so it grades exactly as before.

⚠️ **Reads `prescribed_set` via `core.training.session_log.session_detail` only**
-- never `session -> card -> slot`. That join is exactly what LVTM-0032's
freeze forbids: editing a mutable Card/Slot must never rewrite what a
past Session actually asked for.

⚠️ **"Program active" resolves through `core.training.program_active
.resolve_active_as_of`, never the plain `program.active` column** -- that
column is a denormalized live cache; reading it from this closed-period
fold would be the exact history-rewriting bug `program_active_version`
(migration `0031`, H3) was created to prevent.

⚠️ **`habit_day_completeness` resolves "active" BEFORE ever looking for a
Session, and that order is load-bearing (fix pass, H2).** Checking for a
Session first let an inactive day's leftover (or mistakenly-opened)
Session get graded by its own partial set count instead of reading as
"nothing is being graded here" -- and voiding that Session then LAUNDERED
a bad day into full marks, since no-Session-on-an-inactive-day already
read `Fraction(1)`. See that function's own docstring for the exact
before/after. Resolving active first makes an inactive day return `1`
unconditionally, Session or not, so there is no longer a "delete the
record, get a better score" path through this primitive.

⚠️ **Only ever called for a day a real Habit Completion happened.**
Neither caller asks "was Completeness satisfied on an arbitrary
calendar day" -- `fold_habit_economy` calls it once per actual logged
completion date, and `heatmap` averages it over the same completions a
MET period's own verdict already counted. A day with no Habit Completion
at all is never priced or graded by this module, by construction.

⚠️ No wall-clock calls anywhere in this module -- every function that
needs "today" takes it as an explicit parameter (none currently do;
`day` is always a past, already-occurred date supplied by the caller).
"""
from __future__ import annotations

import sqlite3
from datetime import date
from fractions import Fraction
from typing import Iterable

from core.training.cardio_completeness import session_cardio_units
from core.training.program_active import resolve_active_as_of
from core.training.session_log import session_detail


def _program_for_habit(conn: sqlite3.Connection, habit_id: int) -> sqlite3.Row | None:
    """The Program linked to `habit_id`, if any -- `program.habit_id` is
    an optional link (migration `0030`), and nothing in this feature
    enforces at most one Program per Habit. Ties break toward the
    lowest id, deterministically, which is an assumption this module
    documents rather than hides: the live database holds exactly one
    Program per linked Habit as of ticket 109, and multiple concurrent
    Programs training the same Habit is out of this ticket's scope.

    ⚠️ Deliberately reads `program`, not `program_live` -- a Session
    already opened against a since-soft-deleted Program keeps its own
    frozen `prescribed_set` rows regardless (LVTM-0032's own "a Session
    already opened against this Program keeps its own frozen rows"), so
    a day graded while the Program was live must keep grading the same
    way after the Program is deleted. `core.economy.fold`'s own "do NOT
    drop entities from the walk" rule, applied to Programs."""
    return conn.execute(
        "SELECT * FROM program WHERE habit_id = ? ORDER BY id LIMIT 1",
        (habit_id,),
    ).fetchone()


def _session_for_day(
    conn: sqlite3.Connection, program_id: int, day: date
) -> sqlite3.Row | None:
    """The Session for `(program_id, day)`, if one was ever opened --
    reads `session_live`, so a VOIDED Session (soft-deleted,
    `core.training.sessions.void_session`) counts as "never opened": the user
    erased it, and `Completeness` must treat that exactly like it never
    happened, the same way a voided `habit_completion` stops counting
    toward a streak. Deliberately regardless of `finished_at` -- an
    opened-but-abandoned Session still has real `logged_set` rows to
    grade against; `finished_at` gates NEW writes
    (`core.training.session_log._require_open_session`), it is not a pricing
    input."""
    return conn.execute(
        "SELECT id FROM session_live WHERE program_id = ? AND occurred_on = ?",
        (program_id, day.isoformat()),
    ).fetchone()


def habit_day_completeness(conn: sqlite3.Connection, habit_id: int, day: date) -> Fraction:
    """`Completeness` for one Habit on one day -- see this module's
    docstring for the three-way formula. Always an exact `Fraction` in
    `[0, 1]`, never a float (LVTM-0030's exactness rule, extended).

    ⚠️ **Fix pass (109, H2): resolves "is the Program active on `day`"
    BEFORE ever looking for a Session, and this ordering is
    load-bearing -- do not swap it back.** The original shipped order
    asked "is there a Session?" first, which let a Session logged on a
    day the Program later resolves INACTIVE still get graded by its own
    (possibly partial) set count instead of by the "nothing is being
    graded here" rule inactive is supposed to mean. That is a real
    laundering path, not a hypothetical: on an inactive day, a Session
    with 2 of 18 sets logged used to grade `Fraction(2, 18)` --
    `fold_habit_economy` would then book `earned 10/9, forgone 80/9,
    PARTIAL` for that day, and VOIDING the bad Session (`core.training.sessions
    .void_session`) made `_session_for_day` return `None`, which fell
    through to the old order's OWN inactive check and returned
    `Fraction(1)` -- `earned 10, forgone [], ALL_SATISFIED`. Deleting the
    record of a bad session bought full marks: LVTM-0014's
    self-reported-magnitude loophole, reached by deleting rather than
    editing. Resolving "active" first closes it structurally: an inactive
    day returns `Fraction(1)` UNCONDITIONALLY, Session or no Session, so
    voiding a Session on an inactive day changes nothing (there was
    nothing to grade either way), and voiding one on an ACTIVE day can
    only ever lower what a live Session already graded -- the same
    lowers-only shape `void_set` already proves safe by brute force."""
    program = _program_for_habit(conn, habit_id)
    if program is None:
        return Fraction(1)
    program_id = int(program["id"])

    try:
        active = resolve_active_as_of(conn, program_id, day)
    except ValueError:
        # `day` predates this Program's own first `active` Version --
        # i.e. predates the Program's own existence. LVTM-0034's "no
        # prescription exists" branch: pre-Program history prices exactly
        # as it did before this ticket, with no special-casing by date.
        return Fraction(1)
    if not active:
        # Inactive means nothing is being graded, full stop -- a Session
        # that exists anyway (opened before the Program went inactive, or
        # never cleaned up) must not be consulted at all. See this
        # function's own docstring for the laundering path this ordering
        # closes.
        return Fraction(1)

    session_row = _session_for_day(conn, program_id, day)
    if session_row is None:
        return Fraction(0)
    detail = session_detail(conn, int(session_row["id"]))
    prescribed = int(detail["prescribed_sets"])
    logged = int(detail["logged_sets"])
    bouts, bout_units = session_cardio_units(conn, int(session_row["id"]))
    if bouts:
        return min(Fraction(1), (min(logged, prescribed) + bout_units) / (prescribed + bouts))
    if prescribed <= 0:  # pragma: no cover - open_session refuses an empty card
        return Fraction(1)
    return min(Fraction(1), Fraction(logged, prescribed))


def habit_period_completeness(
    conn: sqlite3.Connection, habit_id: int, completion_dates: Iterable[date]
) -> Fraction:
    """The average `habit_day_completeness` across `completion_dates` --
    the single number `core.economy.heatmap.mark_for_day` uses for a MET period's
    own contribution to a day's Mark (LVTM-0022/LVTM-0034). Built from
    the identical per-day primitive pricing uses, so the Mark and the XP
    fold can never disagree about any one day's number; only their
    aggregation differs (XP prices each date separately and sums the
    exact Fractions, the Mark averages them into one period verdict).

    Returns `Fraction(1)` for an empty sequence -- defensive only; every
    real caller passes at least one date for a MET period, since a period
    cannot be MET with zero completions."""
    dates = list(completion_dates)
    if not dates:  # pragma: no cover - defensive; a MET period has >=1 completion
        return Fraction(1)
    total = sum((habit_day_completeness(conn, habit_id, d) for d in dates), Fraction(0))
    return total / len(dates)
