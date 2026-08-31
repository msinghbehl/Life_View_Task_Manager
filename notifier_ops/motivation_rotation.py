"""Motivation rotation (07 D4) -- derived history first, then unseen,
then least-recently-shown, on a 30-day cool-down that degrades to plain
LRU when the pool is smaller than the window.

⚠️ **The three stated rules collapse into one sort, deliberately.**
"Unseen first, else least-recently-shown, with a 30-day cool-down that
degrades to LRS when the pool is smaller than the window" is exactly what
a single sort by `(has been shown at all, last_shown_on, id)` produces:
an item never shown sorts before every shown item (satisfying "unseen
first" with no separate branch); among shown items the *oldest*
`last_shown_on` sorts first (plain LRS); and if the live pool has fewer
than ~30 items, that same LRS ordering is *already* what "degrading to
LRS" asks for, because there objectively are not 30 other items to
absorb a 30-day gap. No exclusion window is computed anywhere in this
module -- there is nothing to reset, ever (LVTM-0006's own "unseen means
absent from the fold, which never needs resetting").

⚠️ No `seen`/`shown` boolean column exists anywhere this module reads --
`core.motivation.last_shown_on` folds `motivation_shown` fresh on every
call, exactly as designed in phase 8.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date

from core.motivation import last_shown_on, list_live_motivation, record_shown
from notifier_ops.derived_history import best_ever_line


@dataclass(frozen=True)
class ClipPick:
    caption: str
    file_id: str | None  # None for a derived-history text-only pick
    clip_type: str | None


def _pick_live(conn: sqlite3.Connection, kind: str) -> sqlite3.Row | None:
    rows = [r for r in list_live_motivation(conn) if r["kind"] == kind]
    if not rows:
        return None

    def sort_key(row: sqlite3.Row) -> tuple[bool, str, int]:
        last = last_shown_on(conn, row["id"])
        return (last is not None, last or "", int(row["id"]))

    rows.sort(key=sort_key)
    return rows[0]


def pick_and_record_quote(conn: sqlite3.Connection, slot: str, today: date) -> str | None:
    """The Check-in's own trailer line -- derived history first
    (07 D4's "not a library at all"), then a rotated quote. `None` only
    when the library is entirely empty and nothing is derivable, which
    07 D5 accepts ("if the generation call fails, no line appears")."""
    derived = best_ever_line(conn, today)
    if derived is not None:
        return derived

    row = _pick_live(conn, "quote")
    if row is None:
        return None
    record_shown(conn, int(row["id"]), slot=slot, shown_at=today.isoformat())
    return f"\U0001f4ac {row['body']}"


def pick_and_record_clip(conn: sqlite3.Connection, slot: str, today: date) -> ClipPick | None:
    """The Last Call's own trailer clip -- same derived-history-first
    rule, rendered as a caption-only `ClipPick` (no `file_id`) when a
    derived line wins, since it is text, not media."""
    derived = best_ever_line(conn, today)
    if derived is not None:
        return ClipPick(caption=derived, file_id=None, clip_type=None)

    row = _pick_live(conn, "clip")
    if row is None:
        return None
    record_shown(conn, int(row["id"]), slot=slot, shown_at=today.isoformat())
    caption = row["caption"] or "A little motivation."
    return ClipPick(caption=caption, file_id=row["file_id"], clip_type=row["clip_type"])
