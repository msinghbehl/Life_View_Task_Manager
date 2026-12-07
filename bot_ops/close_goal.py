"""Closing an Overdue Goal from its Check-in (ticket 163 D2).

The Check-in's Achieved / Missed tap writes nothing: `notifier_ops` returns
a proposal and `bot_transport` parks it behind the same ✅/✖ pending
mechanism every gated write uses (LVTM-0029). Only this module's
`confirm_close_goal` writes, through `core.goals`.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date

from bot_ops.receipts import Receipt
from core.goal_closed import already_closed_text
from core.goals import get_goal_or_raise, mark_achieved, mark_missed


@dataclass(frozen=True)
class CloseGoalOperation:
    goal_id: int
    outcome: str  # "achieved" | "missed"


def confirm_close_goal(conn: sqlite3.Connection, op: CloseGoalOperation, today: date) -> Receipt:
    goal = get_goal_or_raise(conn, op.goal_id)
    # ⚠️ Closed on the web (or by an earlier tap) since the question was
    # asked: words, never a raise (`bot.py` turns a raise into silence).
    closed = already_closed_text(goal)
    if closed is not None:
        return Receipt(closed, "goal", op.goal_id)
    (mark_achieved if op.outcome == "achieved" else mark_missed)(conn, op.goal_id, today)
    return Receipt(f'🏁 "{goal["name"]}" closed: {op.outcome.capitalize()}.', "goal", op.goal_id)
