"""The Shield half of a streak-panel row, at `window=today`.

Everything here is derived on read from `core` (LVTM-0006), so the client
never carries a copy of the milestone rule: the ring and the detail sheet
only draw these.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.period_outcomes import SHIELD_CAP, next_shield_milestone, previous_shield_milestone
from core.shield_announcement import allowance_shield_earned_at, habit_shield_earned_at


def shield_fields(
    conn: sqlite3.Connection, entity_kind: str, entity_id: int, viewing: date, streak_now: int
) -> dict[str, int | None]:
    earned = habit_shield_earned_at if entity_kind == "habit" else allowance_shield_earned_at
    return {
        "next_shield_at": next_shield_milestone(streak_now),
        "prev_shield_at": previous_shield_milestone(streak_now),
        "shield_cap": SHIELD_CAP,
        # ⚠️ Set for exactly the one period after the milestone closed, then
        # null again by itself. The Shield does not exist on the tick, so
        # this is how it gets announced without a stored "seen" flag.
        "shield_earned_at": earned(conn, entity_id, viewing),
    }
