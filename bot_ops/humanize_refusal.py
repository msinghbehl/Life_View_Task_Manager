"""Translate entity IDs to names at the message boundary.

When a refusal from `core/` reaches the user, it carries internal row ids
like "habit 7" or "allowance 5". Users never see these ids elsewhere, so
they read as internal errors and undermine confidence in the rest of the
message (ticket 38 D1).

This module translates `habit 7` → `"Gym"` at the one place a refusal
becomes user-facing text: the exception catch in `bot_ops/execute.py` and
`bot_transport.callbacks.handle_callback_query`.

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
        column = "body" if entity_type == "item" else "name"
        try:
            row = conn.execute(
                f"SELECT {column} AS label FROM {_TABLES[entity_type]} WHERE id = ?",  # noqa: S608
                (int(match.group(2)),),
            ).fetchone()
        except (sqlite3.Error, OverflowError, ValueError):
            # ⚠️ Cosmetics must never cost the user their message. This
            # function runs on the way to *delivering a refusal*, so a raise
            # here is swallowed by `bot.py`'s poller and the person is left
            # with silence -- strictly worse than the leaked id this exists
            # to hide. An id too large for SQLite raises OverflowError, which
            # is not a `sqlite3.Error`, so it must be named explicitly.
            return match.group(0)
        if row is None:
            return match.group(0)
        # ⚠️ Returned from a function, never as a string template, so a name
        # containing a backslash or `\1` is inserted literally rather than
        # being read as a backreference by `re.sub`.
        return f'"{str(row["label"])[:40]}"'

    # ⚠️ The pattern deliberately requires the id to be followed by a
    # non-word boundary and does not know *where* in the sentence it sits,
    # so it would also rewrite "item 5" appearing inside quoted user text.
    # No refusal in `core/` embeds a user-supplied body or note today --
    # they carry bare ids only -- but that is an assumption about other
    # functions, which CLAUDE.md rightly calls a tripwire rather than a
    # guarantee. Before adding a refusal that interpolates user content,
    # scope this match or exempt that message.
    return re.sub(
        r"\b(habit|allowance|goal|item)\s+(\d+)\b",
        replace_id,
        text,
        flags=re.IGNORECASE,
    )


# The four base tables, mapped from the keyword the pattern matches. A
# table name is interpolated into SQL below, so it comes from this dict and
# never from message text; the id is always a bound parameter.
_TABLES = {"habit": "habit", "allowance": "allowance", "goal": "goal", "item": "item"}
