"""Naming what produced each Forgone XP unit (ticket 76).

⚠️ `Growth` rendered Forgone as a bare integer and nothing else, so
"10 XP forgone" was unattributable: it named no entity, no day and no
reason. The user's report is the whole specification — *"I woke up and
saw 10 in forgone XP, but I have no clue what caused this."*

**This module explains; it never decides.** Every verdict comes from
`core.economy_fold.forgone_events`, which is the same walk the headline
figure sums — so a row here can never claim a failure the economy did not
book, and the rows can never fail to add up to the total
([LVTM-0026](../docs/adr/0026-the-economy-is-a-fold-not-a-ledger.md): the
economy is a fold). What is reconstructed here is only the *context* of
an event the fold already produced: which period it fell in, what was
logged against it, and what it was judged against.

⚠️ **Nothing here is stored** (LVTM-0006). These rows are derived on
every read, exactly like the figure they explain.

⚠️ **No repair is performed or prescribed.**
[LVTM-0025](../docs/adr/0025-a-correction-differs-a-backfill-completes.md)
forbids inferring a Correction from a Backfill, and the size of a
discrepancy is explicitly not evidence of which was meant. So a row
states the *facts the verdict was computed from* and stops there; reading
"2 logged against a cap of 1.17" is what lets a human decide whether the
log was wrong, the bound was wrong, or nothing was wrong at all.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date
from fractions import Fraction

from core.allowance_buffer import buffer_version_pairs
from core.week_start import week_period_for
from core.allowance_log import (
    AllowancePeriod,
    Direction,
    _consumed_in_period,
    bound_versions_for,
    calendar_day_period,
    calendar_month_period,
    calendar_week_period,
)
from core.economy_fold import forgone_events
from core.economy_price import round_xp
from core.session_log import session_detail

# ⚠️ Leading-underscore cross-module imports, deliberate -- mirroring this
# file's own `_consumed_in_period` import from `core.allowance_log` above:
# this EXPLAIN layer reconstructs the facts a verdict was computed from
# (which Session, which period) without re-deriving them, never recomputing
# the verdict itself. Promoting these to public names was judged not worth
# the churn for a read-only, same-ticket caller.
from core.training_completeness import _program_for_habit, _session_for_day, habit_day_completeness
from core.versions import Period, blend, segments_for_period
from core.xp_rates import EconomyEntityKind

_TABLE_FOR_KIND = {
    EconomyEntityKind.HABIT: ("habit", "name"),
    EconomyEntityKind.ALLOWANCE: ("allowance", "name"),
    EconomyEntityKind.GOAL: ("goal", "name"),
    EconomyEntityKind.TASK: ("item", "body"),
}


@dataclass(frozen=True)
class ForgoneReason:
    """One explained group of Forgone units.

    ⚠️ Grouped by `(entity, day)`, not one row per event. An
    `n_per_week` Habit that met 1 of 3 emits **three** separate priced
    units for the one period (`core.economy_habit_units`), and listing
    three identical rows would read as three separate failures. `units`
    carries the count so the grouping stays visible rather than hidden.
    """

    entity_kind: str
    entity_id: int
    name: str
    area_id: int | None
    on: date
    xp: int
    units: int
    period_start: date | None
    period_end: date | None
    headline: str
    note: str | None


def _period_for(conn: sqlite3.Connection, period_kind: AllowancePeriod, d: date) -> Period:
    """⚠️ Takes `conn` since ticket 122 — see `core.allowance_log`'s twin."""
    if period_kind is AllowancePeriod.DAY:
        return calendar_day_period(d)
    if period_kind is AllowancePeriod.WEEK:
        return week_period_for(conn, d)
    return calendar_month_period(d)


def _fmt(value: Fraction) -> str:
    """A blended bound is a `Fraction` and usually not a whole number.
    Rendered to 2dp, with an exact integer kept integral so an unchanged
    bound never reads as `1.00` and implies a precision that is not
    there."""
    if value.denominator == 1:
        return str(value.numerator)
    return f"{float(value):.2f}"


def _explain_allowance(conn: sqlite3.Connection, entity_id: int, on: date) -> tuple[str, str | None, Period | None]:
    """Why an Allowance period failed: what was logged, against what.

    ⚠️ The period is clamped to the Allowance's creation day, mirroring
    `core.allowance_log.period_outcomes_for`'s own "Allowance created
    mid-period" rule. Without that clamp the blend would reach back to
    days before any bound Version existed and raise — and, worse, would
    describe a different denominator than the one the verdict used.
    """
    row = conn.execute("SELECT * FROM allowance WHERE id = ?", (entity_id,)).fetchone()
    if row is None:
        return ("Logged more than this Allowance permitted.", None, None)

    versions = [
        (date.fromisoformat(v["effective_from"]), int(v["amount"]))
        for v in bound_versions_for(conn, entity_id)
    ]
    if not versions:
        return ("Logged more than this Allowance permitted.", None, None)

    period = _period_for(conn, AllowancePeriod(row["period"]), on)
    creation = min(d for d, _ in versions)
    judged = Period(start=max(period.start, creation), end=period.end)

    segments = segments_for_period(versions, judged)
    bound = blend(segments)
    consumed = _consumed_in_period(conn, entity_id, judged)
    direction = Direction(row["direction"])

    # ⚠️ Ticket 69: a cap's verdict reads `consumed + buffer`, so the
    # explanation must name the buffer too, or "Logged 2380 against a
    # cap of 2500" reads as MET for a period the economy actually booked
    # Forgone -- the one place a buffer could make this module lie by
    # omission. Always `0` for a `floor` (refused at the write boundary)
    # and for any Allowance with no buffer Version (the synthetic
    # baseline in `buffer_version_pairs`), so the two-line form below is
    # the only new case.
    buffer = blend(segments_for_period(buffer_version_pairs(conn, entity_id), judged))

    if direction is Direction.CAP:
        if buffer > 0:
            headline = (
                f"Logged {consumed} + {_fmt(buffer)} buffer against a cap of {_fmt(bound)}."
            )
        else:
            headline = f"Logged {consumed} against a cap of {_fmt(bound)}."
    else:
        headline = f"Logged {consumed} against a floor of {_fmt(bound)}."

    note = None
    if len(segments) > 1:
        # ⚠️ The single most confusing legitimate outcome in the system,
        # and the one that produced the report behind this ticket: the
        # bound was RAISED during the period and the period was still
        # judged against the day-weighted blend, so the new bound never
        # applied in full. That is CLAUDE.md's own rule working as
        # designed ("a multi-day period is judged against the
        # day-weighted blend"), and it is invisible without being said.
        spans = ", ".join(f"{value} for {days}d" for value, days in segments)
        note = (
            f"The bound changed mid-period ({spans}), so this period was judged "
            f"against the day-weighted blend of {_fmt(bound)} — not the latest value."
        )
    return (headline, note, judged)


def _habit_completed_on(conn: sqlite3.Connection, habit_id: int, on: date) -> bool:
    """Whether a LIVE `habit_completion` row exists for exactly `on` --
    tells a Completeness-graded Forgone group (dated at a real completion
    day) apart from an n_per_week FAILED-week shortfall group (dated at
    `period.end`, a period BOUNDARY, never a day the Habit was actually
    completed). See `_explain_habit`'s docstring for why this matters."""
    row = conn.execute(
        "SELECT 1 FROM habit_completion WHERE habit_id = ? AND completed_on = ? "
        "AND voided_at IS NULL",
        (habit_id, on.isoformat()),
    ).fetchone()
    return row is not None


def _explain_habit(conn: sqlite3.Connection, entity_id: int, on: date, units: int) -> tuple[str, str | None]:
    """⚠️ Deliberately reports the *shortfall* rather than recomputing
    the schedule. `units` is how many required slots the fold priced as
    missed — it is the fold's own count, so it cannot disagree with the
    XP beside it. Re-deriving `satisfied ÷ required` here would be a
    second implementation of LVTM-0022's numerator.

    ⚠️ **Ticket 109 (LVTM-0034): a graded gym day's Forgone unit is a
    different fact than a week's unfilled slot, and gets a different
    headline.** `core.economy_habit_units` only ever books a graded
    Forgone unit dated at an actual completion day with a linked Program
    — re-deriving `habit_day_completeness` for `on` here is how this
    function tells the two apart without the fold passing a reason code:
    `0` means no Session was logged at all (ticket 76's required string,
    "Session not logged"), a value in `(0, 1)` means a Session existed
    but scored under full marks, and `1` (or no linked Program at all)
    falls through to the ordinary per-period shortfall message below.

    ⚠️ **Fix pass (109): the Completeness branch is gated on `on` being a
    day with a real, live Habit Completion** (`_habit_completed_on`
    above), never fired merely because a Program is linked. Without that
    gate, an n_per_week FAILED week's shortfall units — booked by
    `fold_habit_economy` at `period.end`, a period BOUNDARY — asked
    `habit_day_completeness` for that boundary day, got `0`, and printed
    "Session not logged for this gym day" in place of the correct
    per-period shortfall message, with `units` naming a plural shortfall
    under a singular headline. A Completeness-graded group is ALWAYS
    dated at an actual completion day, so requiring a live Completion on
    `on` admits every real Completeness case and excludes every
    period-boundary shortfall that merely shares a `(habit, day)` key."""
    program = _program_for_habit(conn, entity_id)
    if program is not None and _habit_completed_on(conn, entity_id, on):
        completeness = habit_day_completeness(conn, entity_id, on)
        if completeness == 0:
            return ("Session not logged for this gym day.", None)
        if completeness < 1:
            session_row = _session_for_day(conn, int(program["id"]), on)
            if session_row is not None:
                detail = session_detail(conn, int(session_row["id"]))
                return (
                    f"Logged {detail['logged_sets']} of {detail['prescribed_sets']} "
                    "prescribed sets.",
                    None,
                )
    word = "completion" if units == 1 else "completions"
    return (f"{units} required {word} not logged for this period.", None)


def _explain_goal(conn: sqlite3.Connection, entity_id: int, on: date) -> tuple[str, str | None]:
    return (f"Marked missed against a target date of {on.isoformat()}.", None)


def _explain_task(conn: sqlite3.Connection, entity_id: int, on: date) -> tuple[str, str | None]:
    return (f"Due {on.isoformat()} and never completed.", None)


def explain_forgone(
    conn: sqlite3.Connection, since: date, until: date, today: date
) -> list[ForgoneReason]:
    """Every Forgone unit in `[since, until]`, grouped and explained,
    largest XP first then most recent.

    The rows always sum to `core.economy_fold.forgone` over the same
    window, because both read `forgone_events`.
    """
    events = forgone_events(conn, since, until, today)

    # ⚠️ `e.xp` is an exact `fractions.Fraction` (LVTM-0030: Consistency).
    # `ForgoneReason.xp` below is `round_xp`'d once per GROUP -- the point
    # this row's own figure is produced -- never per raw event. Because
    # `core.economy_fold.forgone` rounds once over the window's *whole*
    # raw total rather than per group, a window whose Forgone events span
    # more than one group can disagree with the headline by at most one
    # XP per extra group, the identical "sub-window sums don't
    # reconstruct the whole to the last XP" consequence LVTM-0030 already
    # documents for `growth`. Goals/Tasks/day-one Habits and Allowances
    # (Consistency = 1, an exact integer) never hit this: every fixture
    # in this module's own test suite stays in that exact regime.
    grouped: dict[tuple[str, int, date], list[Fraction]] = {}
    for e in events:
        grouped.setdefault((e.entity_kind.value, e.entity_id, e.on), []).append(e.xp)

    reasons: list[ForgoneReason] = []
    for (kind_value, entity_id, on), xps in grouped.items():
        kind = EconomyEntityKind(kind_value)
        table, name_column = _TABLE_FOR_KIND[kind]
        row = conn.execute(
            f"SELECT {name_column} AS name, area_id FROM {table} WHERE id = ?", (entity_id,)
        ).fetchone()
        name = row["name"] if row is not None else f"{kind_value} #{entity_id}"
        area_id = row["area_id"] if row is not None else None

        period: Period | None = None
        if kind is EconomyEntityKind.ALLOWANCE:
            headline, note, period = _explain_allowance(conn, entity_id, on)
        elif kind is EconomyEntityKind.HABIT:
            headline, note = _explain_habit(conn, entity_id, on, len(xps))
        elif kind is EconomyEntityKind.GOAL:
            headline, note = _explain_goal(conn, entity_id, on)
        else:
            headline, note = _explain_task(conn, entity_id, on)

        reasons.append(
            ForgoneReason(
                entity_kind=kind_value,
                entity_id=entity_id,
                name=name,
                area_id=area_id,
                on=on,
                xp=round_xp(sum(xps, Fraction(0))),
                units=len(xps),
                period_start=period.start if period else None,
                period_end=period.end if period else None,
                headline=headline,
                note=note,
            )
        )

    reasons.sort(key=lambda r: (-r.xp, -r.on.toordinal(), r.entity_kind, r.entity_id))
    return reasons
