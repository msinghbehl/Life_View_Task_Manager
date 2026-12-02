"""How a closed Goal reads in words (ticket 163), shared by the Check-in's
first tap and the ✅ tap that can arrive after the Goal was closed on the
web. One wording, so the two can never disagree."""
from __future__ import annotations

import sqlite3
from datetime import date


def already_closed_text(goal: sqlite3.Row) -> str | None:
    """`None` while the Goal is still open."""
    if goal["achieved_at"] is not None:
        word, iso = "Achieved", goal["achieved_at"]
    elif goal["missed_at"] is not None:
        word, iso = "Missed", goal["missed_at"]
    else:
        return None
    day = date.fromisoformat(iso)
    return f"Already closed as {word} on {day:%b} {day.day} — nothing changed."
