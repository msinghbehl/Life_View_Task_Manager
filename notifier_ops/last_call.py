"""`build_last_call` -- the evening push (CONTEXT.md "Last Call";
LVTM-0015/LVTM-0023's D8: "every candidate is `prevent` by
construction... the function collapses to pure magnitude").

⚠️ **Magnitude here is `current_streak`, a documented simplification,
not `core.economy_price.streak_break_loss`.** Stake's repair-tier
magnitude (`notifier_ops.backfill_candidates`) reads a break that has
already happened, priced by the fold that already ran. A Last Call
candidate's period has **not** closed yet -- there is no booked break to
read, only a hypothetical one, and computing it exactly would mean
re-deriving the fold's own running `banked` total mid-walk (something no
public function currently exposes) or reaching for **Forgone**, which
`notifier_ops.stake`'s own docstring forbids everywhere in this package
for the reasons LVTM-0023 names. `current_streak` is the plain,
inexpensive proxy chosen instead: the longer the live streak, the more
is genuinely at risk tonight, and it is never confused with, nor
computed from, Forgone XP.

Every candidate here is `prevent` tier by construction (no ranking
across tiers is possible or needed); still capped at three (07/14's own
"nine questions is a message nobody answers" applies identically at
21:00).

Dedupe: a single `last_call` row per calendar date guards "did anything
go out tonight at all" -- the ticket does not hand this phase a
per-candidate key the way 14 D7 did for the Check-in's three question
types, and since every Last Call candidate is naturally re-derived fresh
from tonight's own still-open periods (nothing here can be "asked about"
on a different night -- a period that closes tonight cannot still be
open tomorrow night), a single whole-push guard is sufficient and is
the simplest key that cannot double-send within one evening.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.allowance_log import current_streak as allowance_current_streak
from core.allowance_log import is_paused_on as allowance_is_paused_on
from core.allowance_log import remaining
from core.allowances import AllowancePeriod, Direction, get_allowance_or_raise
from core.habit_log import current_streak as habit_current_streak
from core.habit_streak import is_paused_on as habit_is_paused_on
from core.habits import (
    ScheduleKind,
    get_habit_or_raise,
    parse_weekdays,
    schedule_versions_for,
)
from core.periods import (
    calendar_day_period,
    calendar_month_period,
    calendar_week_period,
    weekday_period,
)
from core.versions import resolve_as_of
from notifier_ops.reflection import evening_reflection
from notifier_ops.messages import (
    LastCallPush,
    PushKind,
    QuestionBubble,
    question_keyboard,
)
from notifier_ops.motivation_rotation import pick_and_record_clip
from notifier_ops.stake import Candidate, Tier

MAX_QUESTIONS = 3

_CONTEXT_TEXT = "🌙 Last call."


def _habit_at_risk_tonight(conn: sqlite3.Connection, habit_id: int, today: date) -> bool:
    # ⚠️ A paused period is not at risk -- there is nothing to lose.
    # Nagging about something the user deliberately set aside is worse
    # than saying nothing: it makes the pause look broken, and it trains
    # them to ignore the one push whose whole job is to be worth reading
    # (ticket 88).
    if habit_is_paused_on(conn, habit_id, today):
        return False
    habit = get_habit_or_raise(conn, habit_id)
    versions = schedule_versions_for(conn, habit_id)
    kind = ScheduleKind(versions[0]["schedule_kind"])
    version_today = resolve_as_of(versions, today)

    if kind is ScheduleKind.WEEKDAY_SET:
        weekdays = parse_weekdays(version_today["weekdays"])
        period = weekday_period(today, weekdays)
        if period is None:
            return False
        row = conn.execute(
            "SELECT 1 FROM habit_completion WHERE habit_id = ? AND completed_on = ? "
            "AND voided_at IS NULL",
            (habit_id, today.isoformat()),
        ).fetchone()
        return row is None

    from core.periods import anchored_week_period

    anchor = date.fromisoformat(habit["anchor_date"])
    period = anchored_week_period(today, anchor)
    if period.end != today:
        return False
    target = int(version_today["n_per_week"])  # type: ignore[arg-type]
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM habit_completion WHERE habit_id = ? "
        "AND completed_on >= ? AND completed_on <= ? AND voided_at IS NULL",
        (habit_id, period.start.isoformat(), period.end.isoformat()),
    ).fetchone()
    return int(row["n"]) < target


def _allowance_period(allowance: sqlite3.Row, d: date):
    kind = AllowancePeriod(allowance["period"])
    if kind is AllowancePeriod.DAY:
        return calendar_day_period(d)
    if kind is AllowancePeriod.WEEK:
        return calendar_week_period(d)
    return calendar_month_period(d)


def _allowance_at_risk_tonight(conn: sqlite3.Connection, allowance_id: int, today: date) -> bool:
    if allowance_is_paused_on(conn, allowance_id, today):
        return False  # see `_habit_at_risk_tonight`
    allowance = get_allowance_or_raise(conn, allowance_id)
    if Direction(allowance["direction"]) is not Direction.FLOOR:
        return False  # a Cap never "closes un-met" -- under bound is always fine
    if allowance["archived_from"] is not None and date.fromisoformat(allowance["archived_from"]) <= today:
        return False
    period = _allowance_period(allowance, today)
    if period.end != today:
        return False
    return remaining(conn, allowance_id, today) > 0


def _at_risk_candidates(conn: sqlite3.Connection, today: date) -> list[Candidate]:
    candidates: list[Candidate] = []
    for row in conn.execute("SELECT id, name FROM habit_live ORDER BY id").fetchall():
        habit_id = int(row["id"])
        if not _habit_at_risk_tonight(conn, habit_id, today):
            continue
        streak = habit_current_streak(conn, habit_id, today)
        candidates.append(
            Candidate(
                kind="last_call_habit",
                tier=Tier.PREVENT,
                entity_table="habit",
                entity_id=habit_id,
                entity_name=str(row["name"]),
                question_text=f'"{row["name"]}" closes un-met tonight unless you log it now.',
                secondary_sort=(streak,),
                dedupe_kind="last_call_habit",
                dedupe_entity_id=habit_id,
                dedupe_period_start=today.isoformat(),
            )
        )
    for row in conn.execute("SELECT id, name FROM allowance_live ORDER BY id").fetchall():
        allowance_id = int(row["id"])
        if not _allowance_at_risk_tonight(conn, allowance_id, today):
            continue
        streak = allowance_current_streak(conn, allowance_id, today)
        candidates.append(
            Candidate(
                kind="last_call_allowance",
                tier=Tier.PREVENT,
                entity_table="allowance",
                entity_id=allowance_id,
                entity_name=str(row["name"]),
                question_text=f'"{row["name"]}" hasn\'t reached its Floor -- still time tonight.',
                secondary_sort=(streak,),
                dedupe_kind="last_call_allowance",
                dedupe_entity_id=allowance_id,
                dedupe_period_start=today.isoformat(),
            )
        )
    candidates.sort(key=lambda c: -c.secondary_sort[0])
    return candidates


def build_last_call(conn: sqlite3.Connection, today: date) -> LastCallPush | None:
    """The evening close. Carries the day's reflection always, plus any
    at-risk questions when there are some.

    ⚠️ Ticket 105 / LVTM-0031. This used to return `None` unless
    something was at risk, so the evening only ever arrived to tell you
    what you were about to lose -- on the days you did everything, total
    silence. Now the reflection is the reason it sends and the questions
    ride it, which is the same three pushes doing their job rather than a
    fourth (LVTM-0015).

    ⚠️ On a day with nothing logged it still sends, pointing at the
    window rather than the day. Going quiet would make silence carry
    meaning again, which is the defect being fixed."""
    candidates = _at_risk_candidates(conn, today)[:MAX_QUESTIONS]
    reflection = evening_reflection(conn, today)
    if not candidates and not reflection:
        return None

    question_bubbles = tuple(
        QuestionBubble(
            text=c.question_text,
            keyboard=question_keyboard(c.kind, c.entity_table, c.entity_id, c.dedupe_period_start),
        )
        for c in candidates
    )

    # ⚠️ See `checkin`'s twin (ticket 106): the evening reflection now
    # carries the derived history, so preferring it here silenced the
    # clip every night a personal best was live.
    clip = pick_and_record_clip(conn, "last_call", today, prefer_derived=False)
    # ⚠️ The reflection leads the trailer and the clip follows it: the
    # recognition is the message, the clip is decoration on it.
    trailer = "\n".join([*reflection, *([clip.caption] if clip is not None else [])])

    return LastCallPush(
        kind=PushKind.LAST_CALL,
        context_bubble=_CONTEXT_TEXT,
        question_bubbles=question_bubbles,
        trailer_bubble=trailer,
    )
