"""The bot process's only in-memory state, shared by the message and
callback handlers and by `bot.py`'s notifier tick.

Read and write these as `state.PENDING` / `state.last_chat_id`, never
`from bot_transport.state import last_chat_id`, which copies the value
once and never sees it change.
"""
from __future__ import annotations

from bot_ops.receipts import PendingConfirmation

# In-memory only (single-user, single-process, low volume) -- a pending
# confirmation awaiting a ✅ Run / ❌ Cancel tap. Each entry is a
# PendingConfirmation that carries both the operation and the proposed_date
# (ticket 42: the date when the operation was proposed, used when confirming
# to write against the proposed day rather than the tap day). Lost on restart,
# which only means an unconfirmed operation must be re-sent; nothing is ever
# written from this dict, so losing it loses no data -- and for a creation or
# voice write that is the whole point: an unconfirmed operation simply never
# comes into existence.
PENDING: dict[str, PendingConfirmation] = {}

# ⚠️ Phase 9 addition, additive only: the notifier (`notifier_ops/`) needs
# a destination chat to push into, and this single-user bot has no
# config-time way to know it -- Telegram only reveals a chat id once the
# user has messaged the bot at least once. Restored from the database at
# startup since ticket 101 (`bot.py::run_forever`), so a restart no longer
# mutes the pushes until the next inbound message.
last_chat_id: int | None = None
