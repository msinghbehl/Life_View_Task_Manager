"""The Telegram bot entrypoint (phase 8, ticket 29): real long-polling
and message dispatch. Mirrors `api.py`'s role for `bot_ops/` --
everything importable and testable with no network at all lives in
`bot_ops/`; the two real network clients live in `telegram_client.py`;
this file is deliberately thin plumbing wiring the two together.

⚠️ **No authentication code exists anywhere in this file** (LVTM-0005) --
a Telegram bot token is itself the only credential in play, and this
process never opens a public port; long-polling only ever makes outbound
requests to `api.telegram.org`.

The bot writes through `core/` directly (via `bot_ops/`) and **never**
calls `api.py` over HTTP -- every rule has exactly one implementation
(this project's own `CLAUDE.md`).

Run with `python bot.py`. Required environment variables are documented
in `.env.example` at the repo root.
"""
from __future__ import annotations

import logging
import os
import sys
import time
import uuid
from datetime import UTC, date, datetime
from typing import Any

import httpx

from bot_ops.classifier import ModelCaller
from bot_ops.dispatch import handle_inbound_text
from bot_ops.execute import confirm_operation
from bot_ops.execute_decline import decline_operation
from bot_ops.humanize_refusal import humanize_refusal
from core.unclassified import hold_unclassified
from bot_ops.offset import get_chat_id, get_last_offset, set_chat_id, set_last_offset
from bot_ops.receipts import PendingConfirmation
from bot_ops.transcribe import TranscriptionError, transcribe
from bot_ops.unclassified_ops import retry_unclassified
from core.allowance_log import remaining
from core.db import connect, run_migrations
from core.motivation import add_clip, add_quote
from core.periods import today_pacific
from core.units import Unit
from notifier_ops.answers import answer_checkin, parse_checkin_callback
from notifier_ops.messages import Keyboard, as_transport_payload
from notifier_ops.reminder import handle_done, handle_snooze
from notifier_ops.nightly import run_nightly_checks
from telegram_client import (
    TelegramClient,
    confirmation_keyboard,
    make_model_caller,
    message_link,
)

_logger = logging.getLogger(__name__)

# ⚠️ Phase 9 addition, additive only: the notifier (`notifier_ops/`) needs
# a destination chat to push into, and this single-user bot has no
# config-time way to know it -- Telegram only reveals a chat id once the
# user has messaged the bot at least once. In-memory only, exactly like
# `_PENDING` below: lost on restart, which only means the very first
# scheduled push after a restart waits for the next inbound message
# before it has anywhere to go, never a data-loss concern since nothing
# derived is stored (LVTM-0006).
_LAST_CHAT_ID: int | None = None

# How often `run_forever`'s loop re-checks the notifier's own windows
# (`notifier_ops.schedule`) -- "roughly once a minute" (ticket 30),
# not tied to Telegram's own long-poll cadence.
_NOTIFIER_CHECK_INTERVAL_SECONDS = 60

#: Seconds between `getUpdates` retries while Telegram is unreachable.
#: Deliberately short and NOT backed off -- recovery speed matters more
#: than politeness for a single-user bot, and the failing call is a DNS
#: lookup, not load on Telegram.
_POLL_RETRY_SECONDS = 5

#: Consecutive-failure counts that get a log line, so a long outage
#: leaves a readable trail instead of one line every five seconds.
#: Roughly: immediately, 30s, 1min, 5min, 15min, 1h, then hourly.
_OUTAGE_LOG_AT = frozenset({1, 6, 12, 60, 180, 720})


def should_log_outage(consecutive_failures: int) -> bool:
    """Whether this failure count deserves a log line.

    ⚠️ Pulled out of `run_forever` purely so it can be tested --
    `run_forever` is an unbounded real-network loop and carries
    `pragma: no cover`, so anything left inline is untestable by
    construction. The 2026-09-24 outage was invisible for four hours
    precisely because the only code that knew about it lived there.

    ⚠️ The FIRST failure always logs. A rule that waited for a threshold
    would leave a short outage as silent as the bug being fixed, and a
    short outage that drops a voice note is still a dropped voice note."""
    if consecutive_failures <= 0:
        return False
    return consecutive_failures in _OUTAGE_LOG_AT or consecutive_failures % 720 == 0

DB_PATH_ENV_VAR = "LVTM_DB_PATH"
DEFAULT_DB_PATH = "lifeview.db"
TELEGRAM_TOKEN_ENV_VAR = "TELEGRAM_BOT_TOKEN"

# ⚠️ The bot's entire read-command surface. Deliberately does NOT include
# any streak/Goal/XP view (04 D7/09 D13, LVTM-0009): every command here
# is either a write, or `/remaining`, the one figure Tailscale being off
# does not otherwise let you see. Adding a command means adding it here
# first -- this list is what a "no streak/Goal/XP read command" audit
# actually checks against.
KNOWN_COMMANDS = frozenset({"/start", "/help", "/remaining", "/quote", "/retry"})

# In-memory only (single-user, single-process, low volume) -- a pending
# confirmation awaiting a ✅ Run / ❌ Cancel tap. Each entry is a
# PendingConfirmation that carries both the operation and the proposed_date
# (ticket 42: the date when the operation was proposed, used when confirming
# to write against the proposed day rather than the tap day). Lost on restart,
# which only means an unconfirmed operation must be re-sent; nothing is ever
# written from this dict, so losing it loses no data -- and for a creation or
# voice write that is the whole point: an unconfirmed operation simply never
# comes into existence.
_PENDING: dict[str, PendingConfirmation] = {}


def _get_db_path() -> str:
    return os.environ.get(DB_PATH_ENV_VAR, DEFAULT_DB_PATH)


def _reply_execution_result(telegram: TelegramClient, chat_id: int, result: Any) -> None:
    has_messages = bool(result.receipts or result.questions or result.pending)

    for receipt in result.receipts:
        telegram.send_message(chat_id, receipt.text)
    for question in result.questions:
        telegram.send_message(chat_id, question.text)
    for pending in result.pending:
        key = uuid.uuid4().hex[:12]
        _PENDING[key] = pending
        telegram.send_message(chat_id, pending.prompt_text, reply_markup=confirmation_keyboard(key))

    # D1: a classified message must always answer. A zero-operation
    # classification means the user stated a non-event (skipped the gym,
    # didn't have breakfast, etc.) which is valid and requires no write --
    # the period fold derives the miss from the absence of a completion.
    # But silence reads as a crashed bot from the user's chair, so we send
    # an acknowledgement.
    if not has_messages:
        telegram.send_message(chat_id, "👍 Got it — nothing to log for that.")


def _handle_remaining(conn: Any, telegram: TelegramClient, chat_id: int, today: date) -> None:
    rows = conn.execute("SELECT id, name, unit FROM allowance_live ORDER BY id").fetchall()
    if not rows:
        telegram.send_message(chat_id, "No live Allowances yet.")
        return
    lines = [f"{row['name']}  {Unit(row['unit']).format(remaining(conn, row['id'], today))} left" for row in rows]
    telegram.send_message(chat_id, "\n".join(lines))


def _handle_quote(conn: Any, telegram: TelegramClient, chat_id: int, message: dict[str, Any], body: str) -> None:
    """`/quote <text>` -- the disambiguation mechanism this phase chose
    for capturing a curated quote (07 D4's own instruction: "a quote is
    text, so it needs a prefix to disambiguate from capture"). A Telegram
    slash command is that prefix: it is Telegram's own native, unambiguous
    marker, so a bare text message is never mistaken for a quote and a
    quote is never mistaken for an Item/Note."""
    body = body.strip()
    if not body:
        telegram.send_message(chat_id, "Usage: /quote <the quote text>")
        return
    link = message_link(message["chat"]["id"], message["message_id"])
    add_quote(conn, body, telegram_message_link=link)
    telegram.send_message(chat_id, "✨ Saved to the Motivation library.")


def _handle_media(conn: Any, telegram: TelegramClient, chat_id: int, message: dict[str, Any]) -> None:
    """A video/voice/photo sent to the bot captures its `file_id` as a
    clip (07 D4) -- needs no prefix, since nothing else here takes media."""
    clip_type, file_id = None, None
    if "video" in message:
        clip_type, file_id = "video", message["video"]["file_id"]
    elif "voice" in message:
        clip_type, file_id = "voice", message["voice"]["file_id"]
    elif "photo" in message:
        clip_type, file_id = "photo", message["photo"][-1]["file_id"]  # largest size
    if clip_type is None or file_id is None:
        return

    link = message_link(message["chat"]["id"], message["message_id"])
    caption = message.get("caption")
    add_clip(conn, clip_type, file_id, caption=caption, telegram_message_link=link)
    telegram.send_message(chat_id, "✨ Saved to the Motivation library.")


def _handle_retry(
    conn: Any, telegram: TelegramClient, chat_id: int, text: str, today: date, model: ModelCaller
) -> None:
    parts = text.split(maxsplit=1)
    if len(parts) != 2 or not parts[1].strip().isdigit():
        telegram.send_message(chat_id, "Usage: /retry <unclassified id>")
        return
    unclassified_id = int(parts[1].strip())
    try:
        outcome = retry_unclassified(conn, unclassified_id, today, model)
    except ValueError as exc:
        telegram.send_message(chat_id, f"⚠️ {exc}")
        return
    if outcome.still_unclassified:
        telegram.send_message(chat_id, f"❓ Still couldn't classify #{unclassified_id}. It stays held.")
        return
    assert outcome.result is not None
    _reply_execution_result(telegram, chat_id, outcome.result)


class _NotifierSender:
    """Adapts `notifier_ops.nightly.Sender` to the real `TelegramClient`
    (phase 9 addition). `silent` maps directly onto
    `TelegramClient.send_message`'s `disable_notification` parameter (a
    review-fix addition to that method) -- so "only the first bubble
    buzzes" (`CheckinPush`/`LastCallPush`'s own `disable_notification`
    fields, already correct at the data layer) now actually reaches the
    real Telegram API too, not just this module's own tests."""

    def __init__(self, telegram: TelegramClient, chat_id: int):
        self._telegram = telegram
        self._chat_id = chat_id

    def send(self, text: str, *, keyboard: Keyboard | None, silent: bool) -> None:
        if not text:
            return
        reply_markup = as_transport_payload(keyboard) if keyboard is not None else None
        self._telegram.send_message(
            self._chat_id, text, reply_markup=reply_markup, disable_notification=silent
        )


def _maybe_run_notifier(
    conn: Any, telegram: TelegramClient, model: ModelCaller, last_check: float
) -> float:
    """Phase 9 addition: a thin, throttled tick inside the existing poll
    loop -- no second process, no background thread (CLAUDE.md: "keep
    dependencies minimal"). Runs at most every
    `_NOTIFIER_CHECK_INTERVAL_SECONDS`; every actual scheduling decision
    (which window, which dedupe) lives in `notifier_ops.schedule`/
    `notifier_ops.nightly`, fully unit-tested there with a fixed clock --
    this function only supplies the real one."""
    now_monotonic = time.monotonic()
    if now_monotonic - last_check < _NOTIFIER_CHECK_INTERVAL_SECONDS:
        return last_check
    if _LAST_CHAT_ID is not None:
        try:
            run_nightly_checks(
                conn, datetime.now(), _NotifierSender(telegram, _LAST_CHAT_ID), model  # noqa: DTZ005
            )
        except Exception:  # noqa: BLE001 -- one bad tick must never crash the poller
            _logger.exception("error running nightly notifier checks")
    return now_monotonic


def _transcribe_voice(
    telegram: TelegramClient, chat_id: int, message: dict[str, Any]
) -> str | None:
    """Voice note in, the words spoken out -- or `None` when the audio
    could not be turned into text, having already told the user so.

    ⚠️ Never falls back to saving the note as a Motivation clip. That
    fallback is what the original bug looked like from the outside: the
    capture silently became something else and the receipt confidently
    reported success. A failure here has to read as a failure, so the
    person knows to say it again."""
    try:
        audio = telegram.download_file(message["voice"]["file_id"])
        return transcribe(audio)
    except (TranscriptionError, httpx.HTTPError):
        _logger.exception("voice transcription failed")
        telegram.send_message(
            chat_id,
            "🎤 I couldn't make out that voice note -- nothing was recorded. "
            "Try again, or send it as text.",
        )
        return None


def _handle_message(conn: Any, telegram: TelegramClient, message: dict[str, Any], model: ModelCaller) -> None:
    global _LAST_CHAT_ID
    chat_id = message["chat"]["id"]
    _LAST_CHAT_ID = chat_id
    set_chat_id(conn, chat_id)
    today = today_pacific()  # the one legitimate wall-clock call site for the bot, read once in the right zone

    # ⚠️ Voice is CAPTURE, not media. Ticket 04 settled this -- "voice
    # needs no new design ... `transcribe.py` feeds the same capture path,
    # so spoken amounts reach the same extractor as typed ones" -- but the
    # transcription step was never ported, so voice fell into the
    # media-to-clip branch below and every spoken Completion was filed as a
    # motivational clip, answered with a receipt saying exactly that. Photo
    # and video stay on the clip path: they are how 07 D4 seeds the
    # library, and there is nothing in them to extract.
    from_voice = False
    transcript = None
    if "voice" in message:
        transcript = _transcribe_voice(telegram, chat_id, message)
        if transcript is None:
            return
        text = transcript
        from_voice = True
    elif any(k in message for k in ("video", "photo")):
        _handle_media(conn, telegram, chat_id, message)
        return
    else:
        text = message.get("text", "")

    stripped = text.strip()
    if text.startswith("/quote"):
        _handle_quote(conn, telegram, chat_id, message, text[len("/quote"):])
        return
    if stripped == "/remaining":
        _handle_remaining(conn, telegram, chat_id, today)
        return
    if stripped in ("/start", "/help"):
        telegram.send_message(
            chat_id,
            "Send me anything -- I will capture it. /remaining shows every gauge; "
            "/retry <id> retries a held Unclassified message.",
        )
        return
    if stripped.startswith("/retry"):
        _handle_retry(conn, telegram, chat_id, stripped, today, model)
        return

    outcome = handle_inbound_text(conn, text, today, model, from_voice=from_voice, transcript=transcript)
    if outcome.unclassified_id is not None:
        telegram.send_message(
            chat_id,
            f"❓ I couldn't make sense of that (held as #{outcome.unclassified_id}). "
            f"It is never dropped -- reply /retry {outcome.unclassified_id} to try again.",
        )
        return
    assert outcome.result is not None
    result = outcome.result
    if not (result.receipts or result.questions or result.pending):
        # ⚠️ A zero-Operation classification is the model saying "I
        # understood, and there is nothing to record". Usually true --
        # "skipped the gym today" is a non-event, and the period fold
        # derives the miss from the absence of a completion.
        #
        # But the second simulation caught the same phrase ("read 5 pages
        # before bed") classifying as a completion on two days and as
        # nothing on a third. Before ticket 41 a confused model produced an
        # `Unclassified` row, which is recoverable; an unrecorded
        # acknowledgement is not. So the raw text is held anyway and the
        # reply says how to get it back. An inbox row for a genuine
        # non-event is mild noise; a silently dropped completion breaks a
        # streak and every fold that reads it.
        held = hold_unclassified(
            conn, text, "classified with no operations",
            from_voice=from_voice, transcript=transcript,
        )
        telegram.send_message(
            chat_id,
            f"👍 Got it — nothing logged for that. "
            f"If it should have been, reply /retry {held}.",
        )
        return
    _reply_execution_result(telegram, chat_id, result)


def _handle_callback_query(conn: Any, telegram: TelegramClient, callback: dict[str, Any], today: date) -> None:
    global _LAST_CHAT_ID
    data = callback.get("data", "")
    chat_id = callback["message"]["chat"]["id"]
    _LAST_CHAT_ID = chat_id
    set_chat_id(conn, chat_id)
    # ⚠️ Ticket 99. THREE callback vocabularies reach this handler, and
    # for a long time it understood only the first. The notifier's own
    # buttons (`notifier_ops.messages`) fell straight through to the
    # `_PENDING` miss below and answered "This confirmation has
    # expired." -- blaming timing for wiring that never existed, and
    # teaching the user their taps were too slow. Route by namespace
    # BEFORE touching `_PENDING`, which owns only `confirm:`/`cancel:`.
    if data.startswith("checkin:"):
        _handle_checkin_callback(conn, telegram, callback, data, chat_id, today)
        return
    if data.startswith(("reminder_done:", "reminder_snooze:")):
        _handle_reminder_callback(conn, telegram, callback, data, chat_id, today)
        return

    action, _, key = data.partition(":")
    pending = _PENDING.pop(key, None)
    if pending is None:
        # ⚠️ Now reachable ONLY for a genuine `confirm:`/`cancel:` miss,
        # where "expired" is the truth: `_PENDING` is in-memory, so a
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
            telegram.send_message(chat_id, receipt.text)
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


def _dispatch_update(conn: Any, telegram: TelegramClient, update: dict[str, Any], model: ModelCaller) -> None:
    """One update, handled -- isolated in its own function so
    `run_forever`'s loop can wrap it in a `try/except` per update (review
    fix: an unhandled exception here used to crash the *entire* poller,
    not just skip one update)."""
    if "message" in update:
        _handle_message(conn, telegram, update["message"], model)
    elif "callback_query" in update:
        _handle_callback_query(conn, telegram, update["callback_query"], today_pacific())


def run_forever() -> None:  # pragma: no cover -- real network loop, see module docstring
    token = os.environ.get(TELEGRAM_TOKEN_ENV_VAR)
    if not token:
        raise RuntimeError(f"required environment variable {TELEGRAM_TOKEN_ENV_VAR} is not set")

    conn = connect(_get_db_path())
    run_migrations(conn)

    with httpx.Client() as http_client:
        telegram = TelegramClient(token, http_client)
        model = make_model_caller(http_client)
        # ⚠️ Separate caller, not the same one reused: `notifier_ops.coaching`
        # asks for free prose, never JSON, so it must not carry the
        # classifier's `response_format: json_object` -- OpenAI-family
        # fallback models 400 outright on that combination (see
        # `telegram_client.call_openrouter`'s own docstring).
        prose_model = make_model_caller(http_client, json_mode=False)
        # ⚠️ Review fix: previously a plain local variable defaulting to
        # `None` on every process start. `getUpdates(offset)` is the only
        # thing that tells Telegram's servers "stop redelivering
        # everything up to here" -- if the process crashes (or is
        # restarted by systemd/a VPS reboot) between finishing an update
        # and making that next call, every update since the last
        # successful one is redelivered from scratch. New-row operations
        # write unconditionally with no confirmation step, so a
        # redelivered "gym done, $12 on lunch" silently doubled a
        # Completion and an Entry. Persisting to `bot_offset`
        # (migration 0013) after every update this process finishes
        # handling closes that window.
        offset = get_last_offset(conn)
        # ⚠️ Ticket 101. Restores the notifier's destination from the
        # database, so a restart no longer silences the Check-in and Last
        # Call until the user happens to message first. Telegram never
        # tells a bot where to push -- a chat id is only ever learned
        # from an inbound message -- so holding it in memory alone meant
        # the pushes that exist to announce a problem were muted by
        # exactly the events that cause one (a crash, a power loss, a
        # deploy).
        global _LAST_CHAT_ID
        if _LAST_CHAT_ID is None:
            _LAST_CHAT_ID = get_chat_id(conn)
        # ⚠️ Phase 9 addition: the notifier's own throttled tick -- see
        # `_maybe_run_notifier`'s docstring. `getUpdates`'s own long-poll
        # `timeout` already makes this loop iterate roughly every 30s even
        # with no inbound traffic, so no extra sleep/thread is needed to
        # give the notifier a regular heartbeat.
        last_notifier_check = 0.0

        # ⚠️ Ticket 100. `get_updates` failing used to `sleep(5); continue`
        # in complete silence -- no log line, no counter, nothing. A
        # four-hour outage (2026-09-24: the network dropped, macOS
        # negative-cached `api.telegram.org`, and the cache outlived the
        # outage) was therefore indistinguishable from a quiet afternoon.
        # The bot looked alive in `ps`, wrote no errors, and dropped three
        # voice notes on the floor -- recoverable only because Telegram
        # holds unconfirmed updates for 24h.
        #
        # An outage must leave a trace. `consecutive_failures` is a plain
        # local, not a stored number: it describes THIS process's current
        # connectivity, not domain history, so LVTM-0006 has nothing to
        # say about it.
        consecutive_failures = 0

        while True:
            try:
                updates = telegram.get_updates(offset)
            except httpx.HTTPError as exc:
                consecutive_failures += 1
                # Log the first failure, then back off logarithmically so
                # a long outage leaves a readable trail rather than 720
                # identical lines an hour.
                if should_log_outage(consecutive_failures):
                    _logger.warning(
                        "bot.py: cannot reach Telegram (%s attempt%s, ~%d min): %s: %s",
                        consecutive_failures,
                        "" if consecutive_failures == 1 else "s",
                        consecutive_failures * _POLL_RETRY_SECONDS // 60,
                        type(exc).__name__,
                        exc,
                    )
                time.sleep(_POLL_RETRY_SECONDS)
                continue
            if consecutive_failures:
                _logger.warning(
                    "bot.py: Telegram reachable again after %s failed attempt%s (~%d min)",
                    consecutive_failures,
                    "" if consecutive_failures == 1 else "s",
                    consecutive_failures * _POLL_RETRY_SECONDS // 60,
                )
                consecutive_failures = 0

            for update in updates:
                try:
                    _dispatch_update(conn, telegram, update, model)
                except Exception:  # noqa: BLE001 -- isolate one bad update, never crash the poller
                    _logger.exception("error handling update %s", update["update_id"])
                # Offset advances (and is persisted) regardless of
                # whether handling succeeded or raised -- a permanently
                # malformed update must not be redelivered forever, and
                # the goal here is "never redeliver something already
                # processed," not "retry a broken update indefinitely."
                offset = update["update_id"] + 1
                set_last_offset(conn, offset)

            last_notifier_check = _maybe_run_notifier(conn, telegram, prose_model, last_notifier_check)


if __name__ == "__main__":  # pragma: no cover
    # Configured here, not at import time: `basicConfig` mutates the
    # *root* logger, so doing it at module scope silently forced every
    # importer (both bot test modules, any future script) to ERROR-only
    # global logging as an import side effect. Only the entrypoint gets
    # to decide a process-wide logging policy.
    #
    # stderr specifically, because launchd captures this process's stderr
    # into `logs/bot.error.log` -- the file that is actually read when the
    # bot misbehaves. Routing these anywhere else loses them.
    logging.basicConfig(
        level=logging.ERROR,
        format="bot.py: %(message)s",
        stream=sys.stderr,
    )
    try:
        run_forever()
    except RuntimeError as exc:
        _logger.error(str(exc))
        sys.exit(1)
