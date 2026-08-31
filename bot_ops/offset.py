"""The persisted Telegram long-poll offset (phase 8 review fix; migration
`0013_bot_offset.sql`).

⚠️ Read `bot.py::run_forever`'s docstring / the migration's own comment
for the full failure mode this closes: without persisting the offset,
`getUpdates` redelivers every update since the last successful call on
any process restart, and new-row operations (Item/Entry/Completion/
Reading) write unconditionally with no confirmation step -- so a
redelivered message silently doubled a write. Only two functions; no
wall-clock call, no Telegram network call, fully testable against a
plain migrated connection like every other `core`-adjacent module.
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
