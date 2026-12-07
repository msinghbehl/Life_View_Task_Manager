"""Inbound messages: commands, voice, media, and capture text.

Moved verbatim from `bot.py` (ticket 126, item 5). The capture rules
live in `bot_ops`; this module only routes a message to them and sends
what comes back.
"""
from __future__ import annotations

import logging
import uuid
from datetime import date
from typing import Any

import httpx

from bot_ops.dispatch import handle_inbound_text
from bot_ops.offset import set_chat_id
from bot_ops.transcribe import TranscriptionError, transcribe
from bot_ops.unclassified_ops import retry_unclassified
from bot_transport import state
from core.allowance_log import remaining
from core.model_caller import ModelCaller
from core.motivation import add_clip, add_quote
from core.periods import today_pacific
from core.unclassified import hold_unclassified
from core.units import Unit
from clients.openrouter import call_openrouter_audio
from clients.telegram import TelegramClient, buttons_keyboard, confirmation_keyboard, message_link

_logger = logging.getLogger(__name__)

# ⚠️ The bot's entire read-command surface. Deliberately does NOT include
# any streak/Goal/XP view (04 D7/09 D13, LVTM-0009): every command here
# is either a write, or `/remaining`, the one figure Tailscale being off
# does not otherwise let you see. Adding a command means adding it here
# first -- this list is what a "no streak/Goal/XP read command" audit
# actually checks against.
KNOWN_COMMANDS = frozenset({"/start", "/help", "/remaining", "/quote", "/retry"})


def reply_execution_result(telegram: TelegramClient, chat_id: int, result: Any) -> None:
    has_messages = bool(result.receipts or result.questions or result.pending)

    # Buttons on a receipt or question are stateless (ticket 74), so they
    # need no `state.PENDING` entry, unlike the ✅ prompts below.
    for reply in (*result.receipts, *result.questions):
        telegram.send_message(chat_id, reply.text, reply_markup=buttons_keyboard(reply.buttons))
    for pending in result.pending:
        key = uuid.uuid4().hex[:12]
        state.PENDING[key] = pending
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
    conn: Any, telegram: TelegramClient, chat_id: int, text: str, today: date, model: ModelCaller,
    food_model: ModelCaller | None = None,
) -> None:
    parts = text.split(maxsplit=1)
    if len(parts) != 2 or not parts[1].strip().isdigit():
        telegram.send_message(chat_id, "Usage: /retry <unclassified id>")
        return
    unclassified_id = int(parts[1].strip())
    try:
        outcome = retry_unclassified(conn, unclassified_id, today, model, food_model=food_model)
    except ValueError as exc:
        telegram.send_message(chat_id, f"⚠️ {exc}")
        return
    if outcome.still_unclassified:
        telegram.send_message(chat_id, f"❓ Still couldn't classify #{unclassified_id}. It stays held.")
        return
    assert outcome.result is not None
    reply_execution_result(telegram, chat_id, outcome.result)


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
        return transcribe(audio, call_audio_model=call_openrouter_audio)
    except (TranscriptionError, httpx.HTTPError):
        _logger.exception("voice transcription failed")
        telegram.send_message(
            chat_id,
            "🎤 I couldn't make out that voice note -- nothing was recorded. "
            "Try again, or send it as text.",
        )
        return None


def handle_message(
    conn: Any, telegram: TelegramClient, message: dict[str, Any], model: ModelCaller,
    food_model: ModelCaller | None = None,
) -> None:
    chat_id = message["chat"]["id"]
    state.last_chat_id = chat_id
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
        _handle_retry(conn, telegram, chat_id, stripped, today, model, food_model)
        return

    outcome = handle_inbound_text(
        conn, text, today, model, from_voice=from_voice, transcript=transcript, food_model=food_model
    )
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
    reply_execution_result(telegram, chat_id, result)
