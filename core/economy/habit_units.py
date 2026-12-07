"""A single Habit's economy fold -- earned, Forgone and streak-break-loss
events, priced per **required completion** (ticket 26; LVTM-0013), with
each unit re-priced by Consistency (ticket 59; LVTM-0030) and, for a
Habit linked to a graded gym Program, by Session Completeness (ticket
109; LVTM-0034): a MET unit's `price(...)` call takes the Habit's own
`core.training.completeness.habit_day_completeness` for that date, and if
it reads below `1` a SECOND `price(met=False, completeness=1-c)` call
books the untrained remainder as a new Forgone unit on the same day --
"finishing 12 of 18 sets multiplies the completion by 12/18 and Forgoes
the rest", literally. `Completeness` defaults to `1` everywhere else, so
every non-Gym Habit and every Gym day with no linked Program is priced
byte-identically to before this ticket.

⚠️ **Every `price(...)` call below passes `streak_entered`, the Streak
`fold.streak_after` had reached *before* the period being priced** --
`fold.streak_after[i - 1]`, zero at `i = 0` -- never `fold.streak_after[i]`,
which `is_milestone_streak` below still reads (the Streak a period
*reaches* is the right input for a milestone; the Streak it was *entered
with* is the right input for a price -- LVTM-0030, "two readings of one
tuple, both correct"). `banked` and every amount flowing into it are kept
as exact `fractions.Fraction`s all the way through this module; nothing
here rounds (see `core.economy.price.round_xp`).

⚠️ **The pricing-unit problem, and this module's documented resolution.**
The ticket's own instruction is: *"priced per required completion, never
per period, so the same commitment expressed as a weekday set or as
N-per-week earns identically."* For a weekday-set Habit, phase 3's period
model already makes each scheduled day its own period -- one period is
one required completion, so "per period" and "per required completion"
already coincide, and pricing is a straight per-period MET/FAILED/
SHIELDED/PAUSED branch.

For an **N-per-week** Habit, phase 3's `period_outcomes_for` bundles the
whole anchored week into ONE period with ONE streak verdict (`met` iff
`completions_that_week >= target`) -- correct and unchanged for the
*streak fold*, but pricing off that single verdict would pay a met
N=5-per-week week 1x the per-unit rate for the whole week, while an
equivalent 5-day weekday-set Habit earns 5x that rate for the same week --
exactly the non-identical-earning bug the ticket names.

**Resolution, deliberate and documented:** for *pricing* purposes only
(the streak fold below is untouched, reused directly from
`core.habit_log`/`core.period_outcomes`), this module decouples "was this
individual required slot filled" from "did the week as a whole verdict
`met`/`failed`/`shielded`":

- Each **actual** Completion logged within an N-per-week period earns
  individually, priced at its own date, up to `target` many -- an
  (N+1)th completion in an already-`met` week earns nothing extra, since
  only N were ever required.
- Each **unfilled** slot, `max(0, target - actual)`, is Forgone --
  **but only when the period's own fold verdict is `FAILED`**. A
  `SHIELDED` week's shortfall costs nothing in Forgone either
  (LVTM-0014's "a spent Shield costs nothing in either fold" reads
  literally: the fold, not merely the streak). A week with 3 of 5
  required completions logged therefore produces 3 earned units and
  either 2 Forgone units (verdict `FAILED`) or 0 (verdict `SHIELDED`),
  even though the streak fold marks that week `failed` or `shielded`
  respectively -- pricing and streaking are allowed to read the same log
  two different ways, because LVTM-0022 only demands the *Mark* and the
  XP fold agree, never that "per-unit earned" and "streak verdict" do.

`tests/test_economy_habit_units.py::TestPerRequiredCompletionParity`
builds a weekday-set and an N-per-week Habit over a comparable span and
asserts identical total earned XP -- the regression test this docstring's
interpretation exists to protect.

⚠️ **Mirrors `core.habit_log.period_outcomes_for`'s period-walking loop**,
not the outcome-determination it wraps. This file is not permitted to
edit `core.habit_log` (a phase-3 file), and `period_outcomes_for` itself
returns a bare `list[RawOutcome]` with no period dates attached — so this
module reconstructs the *period boundaries* (never the completion/pause
outcome logic, which is imported and reused verbatim) using the exact
same public primitives (`schedule_versions_for`, `parse_weekdays`,
`resolve_as_of`, `weekday_period`, `anchored_week_period`) the original
loop uses, in the same order, with the same stopping condition. A
defensive `assert len(periods) == len(raw_outcomes)` in `_habit_units`
turns any future drift between the two loops into a loud test failure
instead of a silent mispriced night -- exactly the disagreement class
this phase exists to prevent.

⚠️ No wall-clock calls anywhere in this module.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction

from core.economy.events import PricedEvent
from core.economy.price import (
    is_milestone_streak,
    milestone_bonus,
    price,
    streak_break_loss,
)
from core.habit_log import period_outcomes_for
from core.habits import (
    ScheduleKind,
    get_habit_or_raise,
    parse_weekdays,
    schedule_versions_for,
)
from core.period_outcomes import FoldedOutcome, fold_period_outcomes
from core.periods import Period, anchored_week_period, weekday_period
from core.training.completeness import habit_day_completeness
from core.versions import resolve_as_of
from core.economy.xp_rates import EconomyEntityKind

_KIND = EconomyEntityKind.HABIT


@dataclass(frozen=True)
class HabitEconomyFold:
    earned: tuple[PricedEvent, ...]
    forgone: tuple[PricedEvent, ...]
    breaks: tuple[PricedEvent, ...]


def _habit_period_grid(conn: sqlite3.Connection, habit_id: int, as_of_date: date) -> list[Period]:
    """Every closed period's `(start, end)` boundary, oldest first --
    the same sequence `core.habit_log.period_outcomes_for` walks
    internally, reconstructed here (see module docstring) because that
    function returns no dates at all."""
    habit = get_habit_or_raise(conn, habit_id)
    schedule_versions = schedule_versions_for(conn, habit_id)
    first_kind = ScheduleKind(schedule_versions[0]["schedule_kind"])
    creation_date = date.fromisoformat(schedule_versions[0]["effective_from"])

    periods: list[Period] = []
    if first_kind is ScheduleKind.WEEKDAY_SET:
        cursor = creation_date
        while cursor < as_of_date:
            version = resolve_as_of(schedule_versions, cursor)
            weekdays = parse_weekdays(version["weekdays"])
            day_period = weekday_period(cursor, weekdays)
            if day_period is not None:
                periods.append(day_period)
            cursor += timedelta(days=1)
    else:
        anchor = date.fromisoformat(habit["anchor_date"])
        week_period = anchored_week_period(creation_date, anchor)
        while week_period.end < as_of_date:
            periods.append(week_period)
            week_period = anchored_week_period(week_period.end + timedelta(days=1), anchor)
    return periods


def _live_completions(conn: sqlite3.Connection, habit_id: int) -> list[date]:
    rows = conn.execute(
        "SELECT completed_on FROM habit_completion WHERE habit_id = ? AND voided_at IS NULL",
        (habit_id,),
    ).fetchall()
    return sorted(date.fromisoformat(r["completed_on"]) for r in rows)


def fold_habit_economy(conn: sqlite3.Connection, habit_id: int, as_of_date: date) -> HabitEconomyFold:
    """The full economy fold for one Habit, up to (but never including)
    `as_of_date`'s own still-open period -- mirrors
    `core.habit_log.period_outcomes_for`'s own horizon exactly."""
    schedule_versions = schedule_versions_for(conn, habit_id)
    kind = ScheduleKind(schedule_versions[0]["schedule_kind"])

    periods = _habit_period_grid(conn, habit_id, as_of_date)
    raw_outcomes = period_outcomes_for(conn, habit_id, as_of_date)
    if len(periods) != len(raw_outcomes):  # pragma: no cover - drift guard, see module docstring
        raise RuntimeError(
            f"habit {habit_id}: economy period grid ({len(periods)}) disagrees with "
            f"core.habit_log.period_outcomes_for ({len(raw_outcomes)}) -- the streak "
            "fold and the XP fold have drifted apart"
        )
    fold = fold_period_outcomes(raw_outcomes)

    earned: list[PricedEvent] = []
    forgone: list[PricedEvent] = []
    breaks: list[PricedEvent] = []
    banked = Fraction(0)

    if kind is ScheduleKind.WEEKDAY_SET:
        for i, (period, outcome) in enumerate(zip(periods, fold.outcomes)):
            if outcome is FoldedOutcome.PAUSED:
                continue
            # LVTM-0030: the Streak *entered* -- strictly before this
            # period -- never the Streak this period reaches. Zero at
            # i=0 (a fresh Streak's first period prices at the
            # unmodified rate x weight, this ticket's own title).
            streak_entered = fold.streak_after[i - 1] if i > 0 else 0
            streak_after = fold.streak_after[i]
            if outcome is FoldedOutcome.MET:
                # LVTM-0034 (ticket 109): Completeness re-prices this
                # single-day unit exactly as Consistency does, on both
                # the earned portion (`c`) and -- when the Session was
                # graded below full marks -- a NEW Forgone unit for the
                # untrained remainder (`1 - c`), dated the same day. `c`
                # is `Fraction(1)` for every non-Gym Habit and every Gym
                # day with no linked, graded Program, so this is a pure
                # no-op there (see `core.training.completeness`'s
                # docstring).
                c = habit_day_completeness(conn, habit_id, period.end)
                amount = price(
                    conn, _KIND, habit_id, period.end, True, streak_entered, completeness=c
                )
                earned.append(PricedEvent(_KIND, habit_id, period.end, amount))
                banked += amount
                if c < 1:
                    shortfall = price(
                        conn,
                        _KIND,
                        habit_id,
                        period.end,
                        False,
                        streak_entered,
                        completeness=(1 - c),
                    )
                    forgone.append(PricedEvent(_KIND, habit_id, period.end, shortfall))
                if is_milestone_streak(streak_after):
                    bonus = milestone_bonus(banked)
                    if bonus > 0:
                        earned.append(PricedEvent(_KIND, habit_id, period.end, bonus))
                        banked += bonus
            elif outcome is FoldedOutcome.SHIELDED:
                pass  # no completion happened; banked holds (LVTM-0014)
            else:  # FAILED
                amount = price(conn, _KIND, habit_id, period.end, False, streak_entered)
                forgone.append(PricedEvent(_KIND, habit_id, period.end, amount))
                loss = streak_break_loss(banked)
                if loss > 0:
                    breaks.append(PricedEvent(_KIND, habit_id, period.end, loss))
                banked = Fraction(0)
    else:
        completions = _live_completions(conn, habit_id)
        for i, (period, outcome) in enumerate(zip(periods, fold.outcomes)):
            if outcome is FoldedOutcome.PAUSED:
                continue
            streak_entered = fold.streak_after[i - 1] if i > 0 else 0
            streak_after = fold.streak_after[i]
            version = resolve_as_of(schedule_versions, period.start)
            target = int(version["n_per_week"])  # type: ignore[arg-type]
            in_period = [c for c in completions if period.start <= c <= period.end]
            actual = len(in_period)
            earned_count = min(actual, target)

            for completion_date in in_period[:earned_count]:
                # LVTM-0034: graded per actual completion date, same
                # rule as the weekday-set branch above.
                c = habit_day_completeness(conn, habit_id, completion_date)
                amount = price(
                    conn, _KIND, habit_id, completion_date, True, streak_entered, completeness=c
                )
                earned.append(PricedEvent(_KIND, habit_id, completion_date, amount))
                banked += amount
                if c < 1:
                    shortfall = price(
                        conn,
                        _KIND,
                        habit_id,
                        completion_date,
                        False,
                        streak_entered,
                        completeness=(1 - c),
                    )
                    forgone.append(PricedEvent(_KIND, habit_id, completion_date, shortfall))

            if outcome is FoldedOutcome.MET and is_milestone_streak(streak_after):
                bonus = milestone_bonus(banked)
                if bonus > 0:
                    earned.append(PricedEvent(_KIND, habit_id, period.end, bonus))
                    banked += bonus
            elif outcome is FoldedOutcome.FAILED:
                shortfall = target - actual
                if shortfall > 0:
                    unit_price = price(conn, _KIND, habit_id, period.end, False, streak_entered)
                    for _ in range(shortfall):
                        forgone.append(PricedEvent(_KIND, habit_id, period.end, unit_price))
                loss = streak_break_loss(banked)
                if loss > 0:
                    breaks.append(PricedEvent(_KIND, habit_id, period.end, loss))
                banked = Fraction(0)
            # SHIELDED: shortfall costs nothing in Forgone; banked holds.

    return HabitEconomyFold(earned=tuple(earned), forgone=tuple(forgone), breaks=tuple(breaks))
