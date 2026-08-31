"""`run_nightly_checks` -- the one function `bot.py`'s loop calls once
per tick (roughly once a minute, see `bot.py`'s own docstring for the
exact cadence chosen). Ties `notifier_ops.schedule`'s pure window
predicates to the three push builders and an injected transport, so the
whole thing is testable with a fixed clock and a fake sender -- no real
Telegram call, no real LLM call, ever, at this seam either.

**`Sender` is a `Protocol`, not `telegram_client.TelegramClient`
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
from datetime import datetime
from typing import Protocol

from bot_ops.classifier import ModelCaller
from notifier_ops import coaching, schedule
from notifier_ops.checkin import build_checkin
from notifier_ops.last_call import build_last_call
from notifier_ops.messages import CheckinPush, Keyboard, LastCallPush, ReminderPush
from notifier_ops.reminder import build_reminders
from notifier_ops.sent import NO_ENTITY, record_sent


class Sender(Protocol):
    def send(self, text: str, *, keyboard: Keyboard | None, silent: bool) -> None: ...


@dataclass(frozen=True)
class NightlyResult:
    checkin_sent: bool
    last_call_sent: bool
    reminders_sent: int
    coaching_note_generated: bool
    regenerations_processed: int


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


def _send_reminder(sender: Sender, push: ReminderPush) -> None:
    sender.send(push.text, keyboard=push.keyboard, silent=False)


def run_nightly_checks(conn: sqlite3.Connection, now: datetime, sender: Sender, model: ModelCaller) -> NightlyResult:
    """One tick: check every window/dedupe predicate, build and send
    whatever is due, and process any queued coaching-note
    regenerations. Idempotent -- calling this twice for the same `now`
    sends nothing a second time, because every guard it consults is
    `notifications_sent` itself."""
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

    return NightlyResult(
        checkin_sent=checkin_sent,
        last_call_sent=last_call_sent,
        reminders_sent=len(reminder_pushes),
        coaching_note_generated=coaching_generated,
        regenerations_processed=len(regenerated),
    )
