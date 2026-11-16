"""`run_nightly_checks` -- the one function `bot.py`'s loop calls once
per tick (roughly once a minute, see `bot.py`'s own docstring for the
exact cadence chosen). Ties `notifier_ops.schedule`'s pure window
predicates to the three push builders and an injected transport, so the
whole thing is testable with a fixed clock and a fake sender -- no real
Telegram call, no real LLM call, ever, at this seam either.

**`Sender` is a `Protocol`, not `clients.telegram.TelegramClient`
itself** -- kept as a small seam so this whole module stays testable
with a fake sender and no real Telegram call. `bot.py`'s `_NotifierSender`
adapts the real `TelegramClient` to it, forwarding `silent` onto
`TelegramClient.send_message`'s `disable_notification` parameter (a
review-fix addition to that method), so "only the first bubble buzzes"
reaches the real Bot API, not just this module's own tests.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol

from core.training.block_review import find_weight_goal_id, generate_block_review
from core.model_caller import ModelCaller
from notifier_ops import coaching, schedule
from notifier_ops.checkin import build_checkin
from notifier_ops.countdown_push import build_countdown
from notifier_ops.last_call import build_last_call
from notifier_ops.messages import CheckinPush, CountdownPush, Keyboard, LastCallPush, ReminderPush
from notifier_ops.reminder import build_reminders
from notifier_ops.sent import NO_ENTITY, record_sent


class Sender(Protocol):
    def send(self, text: str, *, keyboard: Keyboard | None, silent: bool) -> None: ...


@dataclass(frozen=True)
class NightlyResult:
    countdown_sent: bool
    checkin_sent: bool
    last_call_sent: bool
    reminders_sent: int
    coaching_note_generated: bool
    regenerations_processed: int
    # Ticket 113. Count of Programs whose Block Review actually fired
    # tonight (cadence due AND the data gate cleared) -- almost always
    # `0`, since the gate refusing is this feature's normal state for
    # weeks (see `_run_block_reviews`'s own docstring). Never drives a
    # push either way; LVTM-0015 makes a review a fact, not a question.
    block_reviews_generated: int


def _send_checkin(sender: Sender, push: CheckinPush) -> None:
    sender.send(push.context_bubble, keyboard=None, silent=push.context_disable_notification)
    for question in push.question_bubbles:
        sender.send(question.text, keyboard=question.keyboard, silent=question.disable_notification)
    sender.send(push.trailer_bubble, keyboard=None, silent=push.trailer_disable_notification)


def _send_last_call(sender: Sender, push: LastCallPush) -> None:
    sender.send(push.context_bubble, keyboard=None, silent=push.context_disable_notification)
    for question in push.question_bubbles:
        sender.send(question.text, keyboard=question.keyboard, silent=question.disable_notification)
    sender.send(push.trailer_bubble, keyboard=None, silent=push.trailer_disable_notification)


def _send_countdown(sender: Sender, push: CountdownPush) -> None:
    sender.send(push.text, keyboard=push.keyboard, silent=push.disable_notification)


def _send_reminder(sender: Sender, push: ReminderPush) -> None:
    sender.send(push.text, keyboard=push.keyboard, silent=False)


def _run_block_reviews(conn: sqlite3.Connection, today: date, model: ModelCaller) -> int:
    """Ticket 113's cadence half of the nightly tick: for every live,
    ACTIVE Program, ask `core.training.block_review.generate_block_review`
    whether tonight is its Block boundary. Almost always a silent
    no-op -- `block_should_end` is false most nights, and even once it
    fires the data gate is this feature's documented normal-for-weeks
    refusal (CLAUDE.md's own framing). Either way this function returns
    with NOTHING sent: a Block Review is a fact (LVTM-0015), so there is
    no push to build here even on the night it actually generates, and
    a `"refused"` gate must never surface as an error -- it is business
    as usual, not a failure this tick should log or alarm on.

    Reads `program.active` directly (the plain, denormalized column),
    never `core.training.program_active.resolve_active_as_of` -- this is "is this
    Program active RIGHT NOW, tonight", the same live-read use
    `core.training.program_active`'s own docstring sanctions, not a closed-period
    fold asking what was true as of some past date.

    If no weight Goal exists yet (`find_weight_goal_id` returns `None`),
    there is nothing to gate against for ANY Program, so this returns 0
    without touching `training_block` at all -- no Block is even
    lazily opened for a Program nothing can yet review."""
    weight_goal_id = find_weight_goal_id(conn)
    if weight_goal_id is None:
        return 0

    program_rows = conn.execute("SELECT id FROM program_live WHERE active = 1").fetchall()
    generated = 0
    for row in program_rows:
        result = generate_block_review(conn, int(row["id"]), weight_goal_id, model, today)
        if result.status == "generated":
            generated += 1
    return generated


def run_nightly_checks(conn: sqlite3.Connection, now: datetime, sender: Sender, model: ModelCaller) -> NightlyResult:
    """One tick: check every window/dedupe predicate, build and send
    whatever is due, and process any queued coaching-note
    regenerations. Idempotent -- calling this twice for the same `now`
    sends nothing a second time, because every guard it consults is
    `notifications_sent` itself."""
    countdown_sent = False
    if schedule.due_countdown(conn, now):
        countdown_push = build_countdown(conn, now.date())
        if countdown_push is not None:
            _send_countdown(sender, countdown_push)
            record_sent(conn, "countdown", countdown_push.goal_id, now.date().isoformat(), now.isoformat())
            countdown_sent = True

    checkin_sent = False
    if schedule.due_check_in(conn, now):
        checkin_push = build_checkin(conn, now.date())
        if checkin_push is not None:
            _send_checkin(sender, checkin_push)
            record_sent(conn, "checkin", NO_ENTITY, now.date().isoformat(), now.isoformat())
            checkin_sent = True

    last_call_sent = False
    if schedule.due_last_call(conn, now):
        last_call_push = build_last_call(conn, now.date())
        if last_call_push is not None:
            _send_last_call(sender, last_call_push)
            record_sent(conn, "last_call", NO_ENTITY, now.date().isoformat(), now.isoformat())
            last_call_sent = True

    reminder_pushes = build_reminders(conn, now)
    for reminder_push in reminder_pushes:
        _send_reminder(sender, reminder_push)

    coaching_generated = False
    if coaching.should_generate_coaching_note(conn, now.date()):
        coaching.generate_coaching_note(conn, coaching.previous_month_start(now.date()), model, now.date())
        coaching_generated = True

    regenerated = coaching.process_due_regenerations(conn, now.date(), model)

    block_reviews_generated = _run_block_reviews(conn, now.date(), model)

    return NightlyResult(
        countdown_sent=countdown_sent,
        checkin_sent=checkin_sent,
        last_call_sent=last_call_sent,
        reminders_sent=len(reminder_pushes),
        coaching_note_generated=coaching_generated,
        regenerations_processed=len(regenerated),
        block_reviews_generated=block_reviews_generated,
    )
