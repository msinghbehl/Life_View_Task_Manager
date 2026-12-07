"""The Telegram connection state this bot must survive a restart with --
the long-poll offset (migration `0013_bot_offset.sql`) and the notifier's
destination chat (migration `0026_bot_chat_id.sql`).

⚠️ Read `bot.py::run_forever`'s docstring / the migration's own comment
for the full failure mode this closes: without persisting the offset,
`getUpdates` redelivers every update since the last successful call on
any process restart, and new-row operations (Item/Entry/Completion/
Reading) write unconditionally with no confirmation step -- so a
redelivered message silently doubled a write. No wall-clock call, no Telegram network call, fully
testable against a plain migrated connection like every other
`core`-adjacent module.
"""
from __future__ import annotations

import sqlite3


def get_last_offset(conn: sqlite3.Connection) -> int | None:
    """The last `update_id` this process finished handling, or `None` on
    a brand-new database (Telegram's own convention: an absent/`None`
    offset means "give me whatever you have")."""
    row = conn.execute("SELECT last_offset FROM bot_offset WHERE id = 1").fetchone()
    if row is None:  # pragma: no cover - defensive; migration always seeds this row
        raise RuntimeError("bot_offset row is missing -- have migrations been run?")
    return None if row["last_offset"] is None else int(row["last_offset"])


def set_last_offset(conn: sqlite3.Connection, offset: int) -> None:
    """Persist the offset immediately after finishing (successfully or
    via a caught failure -- see `bot.py`'s per-update exception
    isolation) one update, so a crash before the *next* `getUpdates`
    call can never redeliver it."""
    conn.execute("UPDATE bot_offset SET last_offset = ? WHERE id = 1", (offset,))
    conn.commit()


def get_chat_id(conn: sqlite3.Connection) -> int | None:
    """The chat the notifier pushes into, or `None` if this database has
    never seen an inbound message.

    ⚠️ Telegram never tells a bot where to push; a chat id is only ever
    learned from an inbound message. Holding it in memory alone (as
    `bot._LAST_CHAT_ID` did) meant every restart silenced the Check-in
    and Last Call until the user happened to message first -- so the
    pushes that exist to announce a problem were muted by exactly the
    events that cause one (ticket 101)."""
    row = conn.execute("SELECT chat_id FROM bot_offset WHERE id = 1").fetchone()
    if row is None:  # pragma: no cover - defensive; migration always seeds this row
        raise RuntimeError("bot_offset row is missing -- have migrations been run?")
    return None if row["chat_id"] is None else int(row["chat_id"])


def set_chat_id(conn: sqlite3.Connection, chat_id: int) -> None:
    """Remember the chat to push into. Idempotent and cheap: called on
    every inbound message, which is also what keeps it correct if the
    chat ever changes."""
    conn.execute("UPDATE bot_offset SET chat_id = ? WHERE id = 1", (chat_id,))
    conn.commit()
