"""When to announce a Shield: the period after it was earned.

`shields_held` folds CLOSED periods only, so a Shield does not exist on
the tick that reaches its milestone, only once that period closes. These
read the same closed-period input and return the milestone streak **if
the most recently closed period earned a Shield**, else `None`
(`FoldResult.shield_earned_by_last_period`). The answer lasts exactly one
period and clears by itself, which is how this announces without a
stored "seen" flag (CLAUDE.md: never store a consumed-flag).
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.allowance_log import period_outcomes_for as allowance_period_outcomes_for
from core.habit_log import period_outcomes_for as habit_period_outcomes_for
from core.period_outcomes import fold_period_outcomes


def habit_shield_earned_at(conn: sqlite3.Connection, habit_id: int, as_of_date: date) -> int | None:
    raw = habit_period_outcomes_for(conn, habit_id, as_of_date)
    return fold_period_outcomes(raw).shield_earned_by_last_period


def allowance_shield_earned_at(
    conn: sqlite3.Connection, allowance_id: int, as_of_date: date
) -> int | None:
    raw = allowance_period_outcomes_for(conn, allowance_id, as_of_date)
    return fold_period_outcomes(raw).shield_earned_by_last_period
