"""The shared push shapes -- `PushKind` (the closed four-member audit
enum), the paired-bubble dataclasses, and the callback-data convention
every question's keyboard uses (LVTM-0015, 20's paired-bubble delivery).

⚠️ **`PushKind` is the load-bearing artifact of this whole phase.**
Exactly four members (LVTM-0015's three, plus the Countdown by LVTM-0037)
-- every push-producing function in `notifier_ops`
(`checkin.build_checkin`, `last_call.build_last_call`,
`reminder.build_reminders`, `countdown_push.build_countdown`) returns a
value tagged against one of these four, and
`tests/test_notifier_push_kinds.py` asserts the enum has exactly four
members and that no other function anywhere under `notifier_ops/`
constructs a push-shaped object outside these four call sites -- the
audit test this phase exists to make possible.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any


class PushKind(Enum):
    """The complete, closed set. A fourth member was added once, by
    LVTM-0037 (the Countdown: a fact, pushed on purpose). A fifth re-opens
    LVTM-0015 again and needs the same argument against the stated test:
    *does this need an answer from me?*"""

    CHECK_IN = "checkin"
    LAST_CALL = "last_call"
    REMINDER = "reminder"
    COUNTDOWN = "countdown"


@dataclass(frozen=True)
class KeyboardButton:
    text: str
    callback_data: str


@dataclass(frozen=True)
class Keyboard:
    """One row of buttons -- Telegram's `inline_keyboard` shape, kept
    transport-agnostic here so tests assert on plain data rather than a
    real `clients.telegram` payload."""

    buttons: tuple[KeyboardButton, ...]


@dataclass(frozen=True)
class QuestionBubble:
    """One Check-in/Last Call question, in its own bubble with its own
    keyboard directly beneath it (20's paired-bubble shape) -- never
    silent, but never the one that buzzes either; only the context
    bubble does (CONTEXT.md "Check-in")."""

    text: str
    keyboard: Keyboard
    disable_notification: bool = True


@dataclass(frozen=True)
class CheckinPush:
    kind: PushKind
    context_bubble: str  # silent
    question_bubbles: tuple[QuestionBubble, ...]  # up to 3, each its own keyboard
    trailer_bubble: str  # silent -- fact lines + quote/coaching note
    context_disable_notification: bool = False  # ⚠️ the ONLY bubble that buzzes
    trailer_disable_notification: bool = True


@dataclass(frozen=True)
class LastCallPush:
    kind: PushKind
    context_bubble: str  # silent -- see checkin's own note; still not the buzzer here
    question_bubbles: tuple[QuestionBubble, ...]  # up to 3, prevent-tier only
    trailer_bubble: str  # silent -- a Motivation clip caption, not a quote
    context_disable_notification: bool = False
    trailer_disable_notification: bool = True


@dataclass(frozen=True)
class ReminderPush:
    kind: PushKind
    text: str
    keyboard: Keyboard  # [Done] [Snooze]
    item_id: int


@dataclass(frozen=True)
class CountdownPush:
    """One bubble, no keyboard (it asks nothing), and it buzzes."""

    kind: PushKind
    text: str
    goal_id: int  # the dedupe key's entity (`notifications_sent`)
    keyboard: Keyboard | None = None
    disable_notification: bool = False


def done_snooze_keyboard(item_id: int) -> Keyboard:
    return Keyboard(
        buttons=(
            KeyboardButton(text="✅ Done", callback_data=f"reminder_done:{item_id}"),
            KeyboardButton(text="⏰ Snooze", callback_data=f"reminder_snooze:{item_id}"),
        )
    )


def question_keyboard(
    kind: str, entity_table: str, entity_id: int, period_start: str
) -> Keyboard:
    """The unambiguous per-question keyboard (CONTEXT.md: "each question
    in its own bubble with its own unambiguous keyboard") -- every legal
    answer for this question `kind` gets its own button:

    - `backfill_habit`/`backfill_allowance` -> Yes / No (did it actually
      happen).
    - `review` -> Progress / Set a date / Abandon.
    - `overdue_goal` -> Achieved / Extend / Missed.
    - `reshape` -> Ask my agent / Later (ticket 170).

    Callback data is namespaced
    `checkin:<kind>:<entity_table>:<entity_id>:<period_start>:<argument>`
    and `bot_transport.callbacks.handle_callback_query` routes on it (ticket 99).

    ⚠️ **`period_start` is in the payload, not re-derived on tap.** A
    Backfill question names a specific past period; without the date a
    "Yes" could only guess which one, and re-running the candidate fold
    at tap time answers a *different* question than the one on screen if
    anything changed in between (logged elsewhere, day rolled over, the
    bot restarted). The period the user was actually looking at is the
    only correct one, so it travels with the button.

    ⚠️ Budget: Telegram caps `callback_data` at 64 bytes.
    `checkin:backfill_allowance:allowance:14:2026-09-20:yes` is 54, and
    `_assert_within_telegram_budget` below fails loudly rather than
    letting Telegram silently reject the keyboard."""
    prefix = f"checkin:{kind}:{entity_table}:{entity_id}:{period_start}"
    labels = {
        "yes": "✅ Yes",
        "no": "❌ No",
        "progress": "📈 Progress",
        "date": "📅 Set a date",
        "abandon": "🗑 Abandon",
        "achieved": "🎉 Achieved",
        "extend": "📅 Extend",
        "missed": "❌ Missed",
        "done": "✅ Done now",
        "skip": "⏭ Skip tonight",
        "ask": "💬 Ask my agent",
        "later": "⏳ Later",
    }
    keyboard = Keyboard(
        buttons=tuple(
            KeyboardButton(text=labels[arg], callback_data=f"{prefix}:{arg}")
            for arg in _arguments_for(kind)
        )
    )
    _assert_within_telegram_budget(keyboard)
    return keyboard


#: Telegram rejects a keyboard whose `callback_data` exceeds this, and it
#: does so by failing the whole send -- so the push would simply not
#: arrive rather than arriving unclickable.
TELEGRAM_CALLBACK_DATA_LIMIT = 64


def _assert_within_telegram_budget(keyboard: Keyboard) -> None:
    for button in keyboard.buttons:
        size = len(button.callback_data.encode("utf-8"))
        if size > TELEGRAM_CALLBACK_DATA_LIMIT:
            raise ValueError(
                f"callback_data {button.callback_data!r} is {size} bytes, over "
                f"Telegram's {TELEGRAM_CALLBACK_DATA_LIMIT}-byte cap -- the whole "
                "push would fail to send rather than arrive unclickable"
            )


def _arguments_for(kind: str) -> tuple[str, ...]:
    if kind in ("backfill_habit", "backfill_allowance"):
        return ("yes", "no")
    if kind == "review":
        return ("progress", "date", "abandon")
    if kind == "overdue_goal":
        return ("achieved", "extend", "missed")
    if kind == "reshape":
        return ("ask", "later")
    if kind in ("last_call_habit", "last_call_allowance"):
        return ("done", "skip")
    raise ValueError(f"unknown question kind {kind!r}")  # pragma: no cover - defensive


def render_checkin_text(push: CheckinPush) -> str:
    """The whole Check-in flattened to plain text, purely for the
    one-phone-screen size proxy (see `notifier_ops.checkin`'s own
    docstring for the exact budget and why this is the chosen proxy) --
    never what is actually sent; the real send is bubble-by-bubble."""
    parts = [push.context_bubble]
    parts.extend(q.text for q in push.question_bubbles)
    parts.append(push.trailer_bubble)
    return "\n".join(p for p in parts if p)


def as_transport_payload(keyboard: Keyboard) -> dict[str, Any]:
    """The Telegram Bot API `inline_keyboard` shape -- the one place this
    package's `Keyboard` touches the real wire format, so a future
    `bot.py` send call is a one-line translation."""
    return {"inline_keyboard": [[{"text": b.text, "callback_data": b.callback_data} for b in keyboard.buttons]]}
