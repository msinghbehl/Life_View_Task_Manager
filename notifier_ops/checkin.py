"""`build_checkin` -- the morning push (CONTEXT.md "Check-in";
LVTM-0015/LVTM-0023; ticket 30).

⚠️ **One-phone-screen sizing proxy, documented rather than merely
asserted.** The ticket calls the three-question cap "a layout
constraint, not a suggestion" but sets no numeric budget. This module
adopts a plain character-count ceiling on `messages.render_checkin_text`
(context + up to 3 questions + trailer, flattened) as the proxy:
**`MAX_CHECKIN_CHARS = 900`** -- roughly what an iPhone SE's screen (the
smallest current target, ~320pt wide) shows across a context line, three
short questions and a two-to-three-line trailer at Telegram's default
message font size before the keyboard buttons push below the fold, based
on ~45-50 visible characters per line and ~18-20 visible lines above a
three-row inline keyboard. It is a proxy, not a pixel measurement --
`tests/test_notifier_checkin.py` asserts a realistic worst-case Check-in
(3 questions, every fact line, a quote) stays under it, and that
exceeding it is a shape a future change must actively avoid, not
silently allow.

⚠️ **Commits its own dedupe rows the moment a question/Pace line is
chosen for inclusion**, rather than waiting for a caller to confirm the
Telegram send succeeded -- this is the deliberate, documented choice,
consistent with every other write function in this codebase committing
on decision rather than on confirmed external delivery (`bot.py`'s own
`TelegramClient.send_message` never checks the response either).
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.coaching_note import latest_coaching_note_for
from notifier_ops.backfill_candidates import backfill_candidates
from notifier_ops.facts import (
    allowance_pace_warnings,
    broken_streak_lines,
    day_ahead_line,
    goal_pace_warnings,
    queue_count_lines,
    spent_shield_lines,
)
from notifier_ops.goal_candidates import overdue_goal_candidates, review_candidates
from notifier_ops.reflection import morning_reflection
from notifier_ops.reshape_candidates import reshape_candidates
from notifier_ops.messages import (
    CheckinPush,
    PushKind,
    QuestionBubble,
    question_keyboard,
)
from notifier_ops.motivation_rotation import pick_and_record_quote
from notifier_ops.sent import record_sent, was_sent
from notifier_ops.stake import Candidate, rank_candidates

MAX_QUESTIONS = 3
MAX_CHECKIN_CHARS = 900

_CONTEXT_TEXT = "☀️ Good morning."


def _previous_month_key(today: date) -> str:
    if today.month == 1:
        return f"{today.year - 1}-12"
    return f"{today.year}-{today.month - 1:02d}"


def _eligible_candidates(conn: sqlite3.Connection, today: date) -> list[Candidate]:
    raw = [
        *backfill_candidates(conn, today),
        *review_candidates(conn, today),
        *overdue_goal_candidates(conn, today),
        *reshape_candidates(conn, today),
    ]
    return [c for c in raw if not was_sent(conn, c.dedupe_kind, c.dedupe_entity_id, c.dedupe_period_start)]


def build_checkin(conn: sqlite3.Connection, today: date) -> CheckinPush | None:
    """Returns `None` on a quiet day (zero questions, zero fact lines
    worth showing) -- LVTM-0015: "only when it has content." A quote or
    coaching note is never, on its own, "content" -- it rides the push,
    it never justifies one (LVTM-0015: "a quote ... can never push on
    its own")."""
    eligible = _eligible_candidates(conn, today)
    ranked = rank_candidates(eligible)
    chosen = ranked[:MAX_QUESTIONS]
    more_count = len(ranked) - len(chosen)

    sent_at = today.isoformat() + "T08:00:00.000000Z"
    for candidate in chosen:
        record_sent(conn, candidate.dedupe_kind, candidate.dedupe_entity_id, candidate.dedupe_period_start, sent_at)

    asked_today = {
        (c.entity_table, c.entity_id) for c in chosen if c.kind in ("backfill_habit", "backfill_allowance")
    }

    fact_lines: list[str] = []

    # ⚠️ Close facts go through the SAME dedupe as Pace, and for the same
    # reason: `all_last_closes` reports the most recently closed period,
    # which for a weekly entity is unchanged for seven days -- so an
    # un-deduped line repeated every morning for a week (ticket 89).
    for close_fact in [
        *spent_shield_lines(conn, today),
        *broken_streak_lines(conn, today, asked_today),
    ]:
        if was_sent(
            conn, close_fact.dedupe_kind, close_fact.entity_id, close_fact.dedupe_period_start
        ):
            continue
        fact_lines.append(close_fact.text)
        record_sent(
            conn,
            close_fact.dedupe_kind,
            close_fact.entity_id,
            close_fact.dedupe_period_start,
            sent_at,
        )

    for warning in [*allowance_pace_warnings(conn, today), *goal_pace_warnings(conn, today)]:
        if was_sent(conn, warning.dedupe_kind, warning.entity_id, warning.dedupe_period_start):
            continue
        fact_lines.append(warning.text)
        record_sent(conn, warning.dedupe_kind, warning.entity_id, warning.dedupe_period_start, sent_at)

    fact_lines.extend(queue_count_lines(conn))
    day_ahead = day_ahead_line(conn, today)
    if day_ahead is not None:
        fact_lines.append(day_ahead)

    # ⚠️ Ticket 105 / LVTM-0031. This used to `return None` whenever
    # nothing was wrong, which meant SILENCE MEANT YOU DID WELL and a
    # message meant you had problems -- the system only ever spoke to you
    # about failure, and trained that association every morning.
    #
    # LVTM-0031 amends LVTM-0015's content test: a generic quote still
    # cannot justify a push, but a true, specific, computed fact about
    # your own effort can. The push count stays at three.
    reflection = morning_reflection(conn, today)
    if not chosen and not fact_lines and not reflection:
        return None

    if today.day == 1:
        note = latest_coaching_note_for(conn, _previous_month_key(today))
        trailer_extra = (
            note["body"]
            if note is not None
            else pick_and_record_quote(conn, "checkin", today, prefer_derived=False)
        )
    else:
        # ⚠️ `prefer_derived=False` (ticket 106). The reflection above
        # already carries derived history -- personal best, consistency,
        # throughput -- so letting `best_ever_line` win here made the
        # bubble claim a personal best twice and cost the quote its slot
        # entirely. 07 D4 preferred derived history because the trailer
        # was the only place it could appear; that stopped being true.
        trailer_extra = pick_and_record_quote(conn, "checkin", today, prefer_derived=False)

    # ⚠️ The reflection leads, ABOVE the facts. A bubble that praised
    # after listing what went wrong would read as consolation; the order
    # is what makes it recognition instead. The questions stay in their
    # own bubbles below either way (LVTM-0020), so this one carries no
    # failure at all.
    trailer_parts = [*reflection, *fact_lines]
    if more_count > 0:
        trailer_parts.append(f"+{more_count} more -> /inbox")
    if trailer_extra:
        trailer_parts.append(trailer_extra)
    trailer = "\n".join(trailer_parts)

    question_bubbles = tuple(
        QuestionBubble(
            text=c.question_text,
            keyboard=question_keyboard(c.kind, c.entity_table, c.entity_id, c.dedupe_period_start),
        )
        for c in chosen
    )

    return CheckinPush(
        kind=PushKind.CHECK_IN,
        context_bubble=_CONTEXT_TEXT,
        question_bubbles=question_bubbles,
        trailer_bubble=trailer,
    )
