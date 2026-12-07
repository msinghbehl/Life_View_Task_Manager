"""The one place a receipt learns the Level moved (LVTM-0040, ticket 125 D4).

The Level is a fold of the log, so a write can lower it as well as raise it
(a void, a late Entry that breaches a Cap). A write that raises it still
rides its own receipt as "Level up!"; one that lowers it says so plainly on
the same receipt -- `Level {after} (was {before}).` -- with no emoji and no
push of its own (LVTM-0015: a fact caused by a write rides that write's
receipt). A write that leaves it alone says neither.
"""
from __future__ import annotations


def level_change_line(level_before: int, level_after: int) -> str | None:
    """The receipt line for a Level that moved, or `None` if it did not."""
    if level_after > level_before:
        return f"🎉 Level up! You're now Level {level_after}."
    if level_after < level_before:
        return f"Level {level_after} (was {level_before})."
    return None
