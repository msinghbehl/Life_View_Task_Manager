"""Inline-keyboard taps: confirmations, Check-in answers, Reminders.

Moved verbatim from `bot.py` (ticket 126, item 5). Also holds
`dispatch_update`, the one entry point `bot.py`'s poll loop calls.
"""
from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Any

from bot_ops.close_goal import CloseGoalOperation
from bot_ops.execute import confirm_operation
from bot_ops.execute_decline import decline_operation
from bot_ops.humanize_refusal import humanize_refusal
from bot_ops.offset import set_chat_id
from bot_ops.receipts import PendingConfirmation
from bot_ops.task_buttons import answer_task_button
from bot_transport import state
from bot_transport.messages import handle_message
from core.change_sets.requests import ACTIONS, answer_request
from core.model_caller import ModelCaller
from core.periods import today_pacific
from notifier_ops.answers import CloseGoalProposal, answer_checkin, parse_checkin_callback
from notifier_ops.reminder import handle_done, handle_snooze
from clients.telegram import TelegramClient, buttons_keyboard, confirmation_keyboard

def handle_callback_query(conn: Any, telegram: TelegramClient, callback: dict[str, Any], today: date) -> None:
    data = callback.get("data", "")
    chat_id = callback["message"]["chat"]["id"]
    state.last_chat_id = chat_id
    set_chat_id(conn, chat_id)
    # ⚠️ Ticket 99. THREE callback vocabularies reach this handler, and
    # for a long time it understood only the first. The notifier's own
    # buttons (`notifier_ops.messages`) fell straight through to the
    # `state.PENDING` miss below and answered "This confirmation has
    # expired." -- blaming timing for wiring that never existed, and
    # teaching the user their taps were too slow. Route by namespace
    # BEFORE touching `state.PENDING`, which owns only `confirm:`/`cancel:`.
    if data.startswith("checkin:"):
        _handle_checkin_callback(conn, telegram, callback, data, chat_id, today)
        return
    if data.startswith(("reminder_done:", "reminder_snooze:")):
        _handle_reminder_callback(conn, telegram, callback, data, chat_id, today)
        return
    # Ticket 167: a Change set's ✅/✗, answered from the database alone.
    if data.startswith("cs:"):
        _handle_change_set_callback(conn, telegram, callback, data, chat_id, today)
        return
    # Ticket 74: stateless Task buttons, answered from the DB alone.
    task_reply = answer_task_button(conn, data, today)
    if task_reply is not None:
        telegram.send_message(chat_id, task_reply)
        telegram.answer_callback_query(callback["id"], "Got it.")
        return

    action, _, key = data.partition(":")
    pending = state.PENDING.pop(key, None)
    if pending is None:
        # ⚠️ Now reachable ONLY for a genuine `confirm:`/`cancel:` miss,
        # where "expired" is the truth: `state.PENDING` is in-memory, so a
        # restart really does drop an unconfirmed operation.
        telegram.answer_callback_query(
            callback["id"],
            "That confirmation is gone — the bot restarted. Send it again.",
        )
        return

    if action == "confirm":
        try:
            # Use the proposed_date from the pending confirmation if available,
            # otherwise fall back to the tap date (today). This ensures voice
            # notes captured late and confirmed after midnight are written to
            # the day they were captured (ticket 42 D2).
            confirm_date = pending.proposed_date if pending.proposed_date is not None else today
            receipt = confirm_operation(conn, pending.operation, confirm_date)
            telegram.send_message(chat_id, receipt.text, reply_markup=buttons_keyboard(receipt.buttons))
        except ValueError as exc:
            humanized = humanize_refusal(conn, str(exc))
            telegram.send_message(chat_id, f"⚠️ {humanized}")
        telegram.answer_callback_query(callback["id"], "Done.")
    else:
        telegram.send_message(chat_id, decline_operation(pending.operation))
        telegram.answer_callback_query(callback["id"], "Cancelled.")


def _handle_checkin_callback(
    conn: Any, telegram: TelegramClient, callback: dict[str, Any],
    data: str, chat_id: int, today: date,
) -> None:
    """A Check-in / Last Call answer. The rules live in
    `notifier_ops.answers`; this function is transport only."""
    answer = parse_checkin_callback(data)
    if answer is None:
        telegram.answer_callback_query(
            callback["id"], "That button is from an older version — ask again."
        )
        return
    reply = answer_checkin(conn, answer, today)
    if isinstance(reply, CloseGoalProposal):
        # Nothing is written until the ✅ tap (`confirm_operation`).
        key = uuid.uuid4().hex[:12]
        state.PENDING[key] = PendingConfirmation(
            CloseGoalOperation(reply.goal_id, reply.outcome), reply.prompt_text, proposed_date=today
        )
        telegram.send_message(chat_id, reply.prompt_text, reply_markup=confirmation_keyboard(key))
        telegram.answer_callback_query(callback["id"], "Confirm?")
        return
    telegram.send_message(chat_id, reply)
    telegram.answer_callback_query(callback["id"], "Got it.")


def _handle_reminder_callback(
    conn: Any, telegram: TelegramClient, callback: dict[str, Any],
    data: str, chat_id: int, today: date,
) -> None:
    """`[✅ Done]` / `[⏰ Snooze]` on a Reminder push. Both answer
    functions already existed in `notifier_ops.reminder`; only the
    routing was missing."""
    action, _, raw_id = data.partition(":")
    try:
        item_id = int(raw_id)
    except ValueError:
        telegram.answer_callback_query(callback["id"], "That button is malformed.")
        return
    try:
        if action == "reminder_done":
            handle_done(conn, item_id, today)
            telegram.send_message(chat_id, f"✅ Task #{item_id} done.")
        else:
            handle_snooze(conn, item_id, datetime.now(UTC))
            telegram.send_message(chat_id, f"⏰ Task #{item_id} snoozed.")
    except ValueError as exc:
        # A refusal must be words: `run_forever` swallows exceptions, so
        # a raise here would be delivered as silence.
        telegram.send_message(chat_id, f"⚠️ {humanize_refusal(conn, str(exc))}")
    telegram.answer_callback_query(callback["id"], "Got it.")


def _handle_change_set_callback(
    conn: Any, telegram: TelegramClient, callback: dict[str, Any],
    data: str, chat_id: int, today: date,
) -> None:
    """`cs:approve:<request_id>` / `cs:discard:<request_id>` on an approval
    request (`bot_ops.change_set_approval`). The rules live in
    `core.change_sets.requests`; this function is transport only."""
    _, action, raw_id = data.split(":", 2) if data.count(":") == 2 else ("", "", "")
    if action not in ACTIONS or not raw_id.isdigit():
        telegram.answer_callback_query(callback["id"], "That button is malformed.")
        return
    telegram.send_message(chat_id, answer_request(conn, int(raw_id), action, today))
    telegram.answer_callback_query(callback["id"], "Got it.")


def dispatch_update(
    conn: Any, telegram: TelegramClient, update: dict[str, Any], model: ModelCaller,
    food_model: ModelCaller | None = None,
) -> None:
    """One update, handled -- isolated in its own function so
    `run_forever`'s loop can wrap it in a `try/except` per update (review
    fix: an unhandled exception here used to crash the *entire* poller,
    not just skip one update)."""
    if "message" in update:
        handle_message(conn, telegram, update["message"], model, food_model)
    elif "callback_query" in update:
        handle_callback_query(conn, telegram, update["callback_query"], today_pacific())
