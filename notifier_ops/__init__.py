"""The notifier: the nightly scheduled job that sends exactly three
kinds of push -- Check-in, Last Call, Reminder -- plus the Motivation
and coaching-note machinery that rides them (phase 9, ticket 30;
LVTM-0006, LVTM-0015, LVTM-0023).

Mirrors `bot_ops/`'s own split: everything here is importable and
testable with **zero network calls** -- no real Telegram send, no real
LLM call, ever. `bot.py` is the one place that wires this package's pure
functions to `clients.telegram.TelegramClient` and the real OpenRouter
caller, exactly as it already does for `bot_ops.classifier`.

⚠️ **The nightly job mutates nothing except `notifications_sent`**
(LVTM-0006) -- every function in this package that decides *whether* to
push reads the domain logs fresh and writes only a dedupe row once a push
is actually sent. No period outcome, streak, shield, Remaining, Pace or
XP figure is ever written here.

⚠️ **Exactly three push kinds, permanently** (LVTM-0015) -- see
`notifier_ops.messages.PushKind`, a closed three-member enum every
push-producing function in this package returns tagged against.
"""
from __future__ import annotations
