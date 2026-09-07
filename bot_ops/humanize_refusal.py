"""Translate entity IDs to names at the message boundary.

When a refusal from `core/` reaches the user, it carries internal row ids
like "habit 7" or "allowance 5". Users never see these ids elsewhere, so
they read as internal errors and undermine confidence in the rest of the
message (ticket 38 D1).

This module translates `habit 7` → `"Gym"` at the one place a refusal
becomes user-facing text: the exception catch in `bot_ops/execute.py` and
`bot.py`'s `_handle_callback_query`.

⚠️ Look up in the BASE tables (`habit`, `allowance`, `goal`, `item`), NOT
the `_live` views. A refusal is quite often *about* a soft-deleted row
("habit 7 is soft-deleted"), and a lookup that returns nothing there would
leave the id showing.

⚠️ If the row does not exist, **leave the text exactly as it was.** A
refusal that survives to the user unchanged is a bad message; a refusal
mangled into something misleading is worse.
"""
from __future__ import annotations

import re
import sqlite3


def humanize_refusal(conn: sqlite3.Connection, text: str) -> str:
    """Replace entity IDs with names in refusal messages.

    Match \\b(habit|allowance|goal|item)\\s+(\\d+)\\b case-insensitively
    and replace with the entity's name. Item uses its body, truncated to
    ~40 chars. If the row does not exist, leave the text unchanged.
    """
    def replace_id(match: re.Match[str]) -> str:
        entity_type = match.group(1).lower()
        entity_id = int(match.group(2))

        if entity_type == "habit":
            row = conn.execute("SELECT name FROM habit WHERE id = ?", (entity_id,)).fetchone()
            if row:
                return f'"{row["name"]}"'
        elif entity_type == "allowance":
            row = conn.execute("SELECT name FROM allowance WHERE id = ?", (entity_id,)).fetchone()
            if row:
                return f'"{row["name"]}"'
        elif entity_type == "goal":
            row = conn.execute("SELECT name FROM goal WHERE id = ?", (entity_id,)).fetchone()
            if row:
                return f'"{row["name"]}"'
        elif entity_type == "item":
            row = conn.execute("SELECT body FROM item WHERE id = ?", (entity_id,)).fetchone()
            if row:
                body = row["body"][:40]
                return f'"{body}"'

        # Row does not exist — leave the text unchanged
        return match.group(0)

    return re.sub(
        r"\b(habit|allowance|goal|item)\s+(\d+)\b",
        replace_id,
        text,
        flags=re.IGNORECASE,
    )
