"""The Motivation library's capture path (07 D4's settled schema,
widened by 18 D4's Telegram-bridge column; phase 8, ticket 29).

Adding is capture (a quote or a clip sent to the bot); retiring, editing
and re-tagging are web-only curation (LVTM-0009) -- `retire_motivation`
is exercised here because a future web route calls it, not because this
phase's bot needs it.

Nothing here stores a `seen`/`shown` flag on `motivation` itself
(LVTM-0006): "shown recently" is folded fresh from the append-only
`motivation_shown` log on every read (`times_shown`, `last_shown_on`).
Rotation policy (least-recently-shown, 30-day cool-down) is phase 9's own
call -- this module only guarantees the fold those rules need is
queryable.

⚠️ No wall-clock calls anywhere in this module -- `record_shown` takes an
explicit `shown_at`; `added_at`/`retired_at` use SQLite's own
`strftime('now')`, matching every other soft-delete timestamp in this
schema.
"""
from __future__ import annotations

import sqlite3

from core.areas import validate_area_id

_CLIP_TYPES = ("video", "voice", "photo")


def add_quote(
    conn: sqlite3.Connection,
    body: str,
    *,
    area_id: int | None = None,
    caption: str | None = None,
    telegram_message_link: str | None = None,
) -> int:
    """Capture a curated quote (07 D4) -- a quote is the purest fact in
    the system, so it needs its own disambiguation from ordinary capture
    (bot.py's `/quote` command); this function only ever writes the row,
    it does not decide how the bot recognised one."""
    body = body.strip()
    if not body:
        raise ValueError("a quote's body must not be empty")
    if area_id is not None:
        validate_area_id(conn, area_id)

    cursor = conn.execute(
        "INSERT INTO motivation (kind, body, area_id, caption, telegram_message_link) "
        "VALUES ('quote', ?, ?, ?, ?)",
        (body, area_id, caption, telegram_message_link),
    )
    motivation_id = cursor.lastrowid
    if motivation_id is None:
        raise RuntimeError("INSERT into motivation did not produce a row id")
    conn.commit()
    return motivation_id


def add_clip(
    conn: sqlite3.Connection,
    clip_type: str,
    file_id: str,
    *,
    area_id: int | None = None,
    caption: str | None = None,
    telegram_message_link: str | None = None,
) -> int:
    """Capture a curated clip (07 D4) -- video needs no prefix, since
    nothing else in this system takes video/voice/photo, so a clip sent
    to the bot is unambiguous. Storage is free: only the Telegram
    `file_id` is kept, never the media itself (07 D4)."""
    if clip_type not in _CLIP_TYPES:
        raise ValueError(f"clip_type must be one of {_CLIP_TYPES}, got {clip_type!r}")
    file_id = file_id.strip()
    if not file_id:
        raise ValueError("a clip's file_id must not be empty")
    if area_id is not None:
        validate_area_id(conn, area_id)

    cursor = conn.execute(
        "INSERT INTO motivation (kind, clip_type, file_id, area_id, caption, telegram_message_link) "
        "VALUES ('clip', ?, ?, ?, ?, ?)",
        (clip_type, file_id, area_id, caption, telegram_message_link),
    )
    motivation_id = cursor.lastrowid
    if motivation_id is None:
        raise RuntimeError("INSERT into motivation did not produce a row id")
    conn.commit()
    return motivation_id


def get_motivation(conn: sqlite3.Connection, motivation_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM motivation WHERE id = ?", (motivation_id,)).fetchone()


def get_motivation_or_raise(conn: sqlite3.Connection, motivation_id: int) -> sqlite3.Row:
    row = get_motivation(conn, motivation_id)
    if row is None:
        raise ValueError(f"Motivation id={motivation_id} does not exist")
    return row


def retire_motivation(conn: sqlite3.Connection, motivation_id: int) -> None:
    """Soft-retire (LVTM-0002) -- web-only curation (LVTM-0009); this
    function is the primitive a future curation route calls."""
    row = get_motivation_or_raise(conn, motivation_id)
    if row["retired_at"] is not None:
        raise ValueError(f"motivation {motivation_id} is already retired")
    conn.execute(
        "UPDATE motivation SET retired_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
        (motivation_id,),
    )
    conn.commit()


def list_live_motivation(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Every non-retired library item, oldest first -- the plain list a
    future curation screen queries."""
    return conn.execute("SELECT * FROM motivation_live ORDER BY added_at, id").fetchall()


# ---------------------------------------------------------------------------
# The "shown" fold (LVTM-0006) -- never a stored flag on `motivation`
# ---------------------------------------------------------------------------


def record_shown(conn: sqlite3.Connection, motivation_id: int, *, slot: str, shown_at: str) -> int:
    """Append one row to the log -- a push actually surfacing this item
    (phase 9's call). `shown_at` is an explicit ISO timestamp, never the
    real wall clock (this project's own "no wall-clock calls" convention),
    so a fixed test can assert an exact `last_shown_on` back."""
    get_motivation_or_raise(conn, motivation_id)
    slot = slot.strip()
    if not slot:
        raise ValueError("slot must not be empty")

    cursor = conn.execute(
        "INSERT INTO motivation_shown (motivation_id, slot, shown_at) VALUES (?, ?, ?)",
        (motivation_id, slot, shown_at),
    )
    row_id = cursor.lastrowid
    if row_id is None:
        raise RuntimeError("INSERT into motivation_shown did not produce a row id")
    conn.commit()
    return row_id


def times_shown(conn: sqlite3.Connection, motivation_id: int) -> int:
    """A genuine `COUNT(*)` fold over `motivation_shown`, never a stored
    column -- the exact "no stored counter" rule LVTM-0006 exists for."""
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM motivation_shown WHERE motivation_id = ?",
        (motivation_id,),
    ).fetchone()
    return int(row["n"])


def last_shown_on(conn: sqlite3.Connection, motivation_id: int) -> str | None:
    """The most recent `shown_at`, or `None` if never shown -- "unseen"
    is folded as *absence from the log*, never a boolean flag."""
    row = conn.execute(
        "SELECT MAX(shown_at) AS last FROM motivation_shown WHERE motivation_id = ?",
        (motivation_id,),
    ).fetchone()
    return row["last"]


# ---------------------------------------------------------------------------
# Editing (web curation)
# ---------------------------------------------------------------------------


def edit_motivation(
    conn: sqlite3.Connection,
    motivation_id: int,
    *,
    body: str | None = None,
    caption: str | None = None,
) -> None:
    """Edit a motivation item's body (quote) or caption. Both are optional;
    at least one must be provided. For a quote, body is the text; for a
    clip, body edits are rejected (LVTM-0009 -- quotes are curated, clips
    are never edited after capture)."""
    row = get_motivation_or_raise(conn, motivation_id)
    if body is None and caption is None:
        return  # no-op

    if body is not None:
        if row["kind"] != "quote":
            raise ValueError("body applies only to a quote, not a clip")
        body = body.strip()
        if not body:
            raise ValueError("a quote's body must not be empty")
        conn.execute("UPDATE motivation SET body = ? WHERE id = ?", (body, motivation_id))

    if caption is not None:
        caption = caption.strip()
        if not caption:
            raise ValueError("caption must not be empty")
        conn.execute("UPDATE motivation SET caption = ? WHERE id = ?", (caption, motivation_id))

    conn.commit()
