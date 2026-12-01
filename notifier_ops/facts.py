"""Check-in fact lines -- never a question, never a push on their own
(LVTM-0015): a spent Shield, a broken streak, a Pace projection, the two
queue counts, the day-ahead line (CONTEXT.md "Check-in").

⚠️ **A "broken streak" fact and a Backfill *question* describe the same
underlying event** -- a Habit/Allowance whose most-recently-closed period
is `FAILED`. This module's own documented, deliberate reading keeps the
two mutually exclusive on any given morning: `broken_streak_lines` takes
the set of entities `notifier_ops.checkin` is *already asking about*
today (as a live, top-3 Backfill question) and reports every other
`FAILED` close as a passive fact instead -- whether that is because its
one-shot Backfill ask already fired on some earlier morning (14 D7:
"asked once, ever"), or because it lost this morning's rank-3 cut
(deferred, not deleted -- 14 D7). Every `FAILED` close therefore surfaces
exactly once per morning, either as the actionable question or as the
acknowledgement, never both and never neither.

`spent_shield_lines` needs no such exclusion and no dedupe: it reads only
the single most-recently-closed period, which changes every night, so it
is naturally a one-morning-only fact with no stored flag required
(LVTM-0006).

Pace warnings are rate-limited through `notifications_sent`'s
`pace_allowance`/`pace_goal` kinds (07 D7) -- **once per Allowance per
period, once per Goal per week** -- so a nominally-behind gauge never
repeats into wallpaper. `notifier_ops.checkin` is the caller that checks
`was_sent`/calls `record_sent`; this module only decides *whether the
arithmetic currently projects a miss*.

⚠️ No wall-clock calls anywhere in this module -- every function takes
`today` explicitly.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date
from fractions import Fraction

from core.allowance_log import is_paused_on, remaining
from core.allowances import AllowancePeriod, Direction, bound_versions_for
from core.goal_extensions import days_until_due
from core.goal_readings import progress
from core.period_outcomes import FoldedOutcome
from core.periods import (
    calendar_day_period,
    calendar_month_period,
    calendar_week_period,
)
from core.unclassified import list_live_unclassified
from core.units import Unit
from core.versions import resolve_as_of
from notifier_ops.period_close import all_last_closes

PACE_ALLOWANCE_KIND = "pace_allowance"
PACE_GOAL_KIND = "pace_goal"
STREAK_BROKE_KIND = "streak_broke"
SHIELD_SPENT_KIND = "shield_spent"


# ---------------------------------------------------------------------------
# Spent Shield / broken streak
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CloseFact:
    """One "this is what happened when that period closed" line, carrying
    the dedupe key that stops it repeating (ticket 89).

    ⚠️ These lines used to be bare strings, and both repeated **daily**.
    `all_last_closes` returns each entity's *most recently closed* period,
    which for a weekly Allowance is the same period for seven days
    running -- so "💔 Private weekly cap's streak broke on 2026-09-12" was sent
    every morning from the 13th to the 19th.

    A fact repeated after it stops being news is worse than one never
    sent: it reads as a system that has lost track, and it trains the
    reader to skim past the bubble that matters.

    The fix is the mechanism CLAUDE.md already specifies and `PaceWarning`
    already uses -- `notifications_sent` keyed
    `(kind, entity, period_start)`, which *structurally* cannot repeat
    within its period, with no threshold to tune. Keyed on
    `period_start`, never on `today`: keying on the send date would let
    the same broken period announce itself again tomorrow, which is the
    bug.
    """

    entity_table: str
    entity_id: int
    text: str
    dedupe_kind: str
    dedupe_period_start: str


def spent_shield_lines(conn: sqlite3.Connection, today: date) -> list[CloseFact]:
    return [
        CloseFact(
            entity_table=c.entity_table,
            entity_id=c.entity_id,
            text=f"🛡 {c.name}'s streak held -- a Shield absorbed last night's miss.",
            dedupe_kind=SHIELD_SPENT_KIND,
            dedupe_period_start=c.period_start.isoformat(),
        )
        for c in all_last_closes(conn, today)
        if c.outcome is FoldedOutcome.SHIELDED
    ]


def broken_streak_lines(
    conn: sqlite3.Connection, today: date, asked_today: set[tuple[str, int]]
) -> list[CloseFact]:
    """`asked_today` is `{(entity_table, entity_id), ...}` for every
    Backfill question actually chosen for today's Check-in -- see this
    module's own docstring for why every other `FAILED` close becomes a
    fact line instead."""
    facts = []
    for c in all_last_closes(conn, today):
        if c.outcome is not FoldedOutcome.FAILED:
            continue
        if (c.entity_table, c.entity_id) in asked_today:
            continue
        facts.append(
            CloseFact(
                entity_table=c.entity_table,
                entity_id=c.entity_id,
                text=f"💔 {c.name}'s streak broke on {c.period_end.isoformat()}.",
                dedupe_kind=STREAK_BROKE_KIND,
                dedupe_period_start=c.period_start.isoformat(),
            )
        )
    return facts


# ---------------------------------------------------------------------------
# Pace
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PaceWarning:
    entity_table: str  # "allowance" | "goal"
    entity_id: int
    text: str
    dedupe_kind: str
    dedupe_period_start: str


def _allowance_period(allowance: sqlite3.Row, d: date):
    kind = AllowancePeriod(allowance["period"])
    if kind is AllowancePeriod.DAY:
        return calendar_day_period(d)
    if kind is AllowancePeriod.WEEK:
        return calendar_week_period(d)
    return calendar_month_period(d)


def allowance_pace_warnings(conn: sqlite3.Connection, today: date) -> list[PaceWarning]:
    """One warning per live, non-`day` Allowance whose average daily
    rate *so far this period*, run forward to the period's end, would
    cross the bound -- a run-rate projection, since neither CONTEXT.md
    nor any shipped ticket hands this phase a precise "projects an
    actual miss" formula (a judgment call, documented here rather than
    silently invented)."""
    warnings: list[PaceWarning] = []
    for row in conn.execute("SELECT * FROM allowance_live ORDER BY id").fetchall():
        if AllowancePeriod(row["period"]) is AllowancePeriod.DAY:
            continue  # Pace is undefined for a day Allowance (elapsed hours are noise)
        if row["archived_from"] is not None and date.fromisoformat(row["archived_from"]) <= today:
            continue

        allowance_id = int(row["id"])
        # ⚠️ A paused period cannot be "on track to miss" -- there is
        # nothing to miss. Same rule as `last_call`, same predicate
        # (ticket 88).
        if is_paused_on(conn, allowance_id, today):
            continue
        period = _allowance_period(row, today)
        bound = int(resolve_as_of(bound_versions_for(conn, allowance_id), today)["amount"])
        rem = remaining(conn, allowance_id, today)
        consumed_so_far = bound - rem
        elapsed_days = (today - period.start).days + 1
        run_rate = Fraction(consumed_so_far, elapsed_days)
        projected_total = run_rate * period.length_days

        direction = Direction(row["direction"])
        projects_miss = (
            projected_total > bound if direction is Direction.CAP else projected_total < bound
        )
        if not projects_miss:
            continue

        unit = Unit(row["unit"])
        verb = "on track to breach" if direction is Direction.CAP else "on track to miss"
        text = f"📊 {row['name']}: {verb} the {unit.value} bound at this rate."
        warnings.append(
            PaceWarning(
                entity_table="allowance",
                entity_id=allowance_id,
                text=text,
                dedupe_kind=PACE_ALLOWANCE_KIND,
                dedupe_period_start=period.start.isoformat(),
            )
        )
    return warnings


def goal_pace_warnings(conn: sqlite3.Connection, today: date) -> list[PaceWarning]:
    """One warning per live, Dated, Measured Goal whose fraction of
    *time* elapsed toward `target_date` exceeds its fraction of
    *distance* covered -- 13 D4's Goal Pace, triggered the same
    run-rate way as the Allowance case above (a documented judgment
    call: neither ticket specifies the trigger threshold precisely)."""
    warnings: list[PaceWarning] = []
    for row in conn.execute(
        "SELECT * FROM goal_live WHERE kind = 'dated' AND measure_kind IS NOT NULL "
        "AND achieved_at IS NULL AND missed_at IS NULL ORDER BY id"
    ).fetchall():
        goal_id = int(row["id"])
        days_left = days_until_due(conn, goal_id, today)
        if days_left <= 0:
            continue  # Overdue Goals are 14/23's own candidate, not a Pace line

        created = date.fromisoformat(str(row["created_at"])[:10])
        target = date.fromisoformat(row["target_date"])
        total_days = (target - created).days
        if total_days <= 0:
            continue
        elapsed_days = (today - created).days

        time_fraction = Fraction(elapsed_days, total_days)
        distance_fraction = progress(conn, goal_id, today=today)
        if time_fraction <= distance_fraction:
            continue  # on pace or ahead

        week_start = today  # weeks-left dedupe key, 13 D4/07 D7's own choice of granularity
        text = f"📊 {row['name']}: behind pace for {row['target_date']}."
        warnings.append(
            PaceWarning(
                entity_table="goal",
                entity_id=goal_id,
                text=text,
                dedupe_kind=PACE_GOAL_KIND,
                dedupe_period_start=calendar_week_period(week_start).start.isoformat(),
            )
        )
    return warnings


# ---------------------------------------------------------------------------
# Queue counts / day-ahead
# ---------------------------------------------------------------------------


def queue_count_lines(conn: sqlite3.Connection) -> list[str]:
    from core.items import count_unsorted_items

    lines = []
    n_unclassified = len(list_live_unclassified(conn))
    if n_unclassified:
        lines.append(f"❓ {n_unclassified} Unclassified message(s) waiting.")
    n_unsorted = count_unsorted_items(conn)
    if n_unsorted:
        lines.append(f"📥 {n_unsorted} Unsorted item(s) waiting.")
    return lines


def day_ahead_line(conn: sqlite3.Connection, today: date) -> str | None:
    """Dated Tasks due today -- covers a timeless dated Task, since the
    Reminder only ever fires for a Task with a time (CONTEXT.md
    "Reminder")."""
    rows = conn.execute(
        "SELECT body FROM item_live WHERE kind = 'Task' AND status = 'Open' "
        "AND due_date = ? ORDER BY id",
        (today.isoformat(),),
    ).fetchall()
    if not rows:
        return None
    names = ", ".join(r["body"] for r in rows)
    return f"📅 Due today: {names}"
