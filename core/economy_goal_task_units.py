"""A single dated Goal's or dated Task's economy fold (ticket 26;
LVTM-0013, LVTM-0014).

Both are **single-event** commitments -- unlike a Habit or Allowance,
neither has a recurring period, so each produces at most ONE priced
event across its whole lifetime, and neither ever contributes to `lost`:
"a Goal or Task that fails registers only in Forgone, because neither
banks anything before completion -- you can only lose what you had"
(CONTEXT.md "Forgone"). There is no `fold_*_lost` here at all.

⚠️ **Overdue, by itself, prices at zero -- deliberately, and this is the
most consequential judgment call in this module.** LVTM-0013's earn/
Forgone mirror table lists a dated Goal's Forgone twin as "Missed /
overdue", which reads two ways: (a) *overdue* itself is a second,
independently-priced Forgone trigger, on top of an eventual `Missed`; or
(b) "overdue" is descriptive prose for what *usually precedes* an
eventual `Missed` call, and only the explicit, dated `mark_missed` event
is what prices. LVTM-0014 is unambiguous and repeated on the other side
of this exact question: *"Overdue Goals and extensions carry no XP cost
at all... punished by slip_count... and the Missed status"* -- and the
validation gate this ticket hands down asks for an explicit zero-price
test named after "overdue Goals... cost zero". Reading (b) is the only
one that test can pass under, so this module implements it: a Dated Goal
that is overdue but still `Active` (no `mark_missed` call yet) prices at
**zero** in every fold; only the explicit `mark_missed` event -- a single
dated fact, exactly mirroring `mark_achieved` -- ever produces a Forgone
unit, priced once at `missed_at`. Flagged here, and in the phase report,
because the ADR text alone does not settle it either way.

A dated **Task** has no equivalent explicit "mark missed" action in
`core.items` (ticket 23 never added one), so its Forgone condition is
necessarily the live one LVTM-0013's table states directly: "due date
passed, not done". That is evaluated exactly once per Task, as of
whatever `today` the caller supplies, and produces a Forgone unit dated
at `due_date` -- mutually exclusive with earning, because a Task is
either `Done` (the earn path) or still `Open` past its due date (the
Forgone path), never both at once for the same lifecycle.

⚠️ No wall-clock calls anywhere in this module -- `fold_task_economy`
takes `today` as an explicit parameter.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date

from core.economy_events import PricedEvent
from core.economy_price import price
from core.goals import GoalKind, get_goal_or_raise
from core.items import Kind, Status, get_item_or_raise
from core.xp_rates import EconomyEntityKind

_GOAL = EconomyEntityKind.GOAL
_TASK = EconomyEntityKind.TASK


@dataclass(frozen=True)
class GoalEconomyFold:
    earned: tuple[PricedEvent, ...]
    forgone: tuple[PricedEvent, ...]


@dataclass(frozen=True)
class TaskEconomyFold:
    earned: tuple[PricedEvent, ...]
    forgone: tuple[PricedEvent, ...]


def fold_goal_economy(conn: sqlite3.Connection, goal_id: int) -> GoalEconomyFold:
    """0 or 1 earned event (`Achieved`), 0 or 1 Forgone event (explicit
    `Missed`), never both -- see this module's docstring for why a
    merely-overdue-but-still-Active Goal is neither. An Open-ended Goal
    has no schedule to earn or forgo against (LVTM-0013: "an Open-ended
    Goal" earns nothing) and always folds to empty."""
    goal = get_goal_or_raise(conn, goal_id)
    if GoalKind(goal["kind"]) is not GoalKind.DATED:
        return GoalEconomyFold(earned=(), forgone=())

    if goal["achieved_at"] is not None:
        achieved_on = date.fromisoformat(goal["achieved_at"])
        amount = price(conn, _GOAL, goal_id, achieved_on, True)
        return GoalEconomyFold(earned=(PricedEvent(_GOAL, goal_id, achieved_on, amount),), forgone=())

    if goal["missed_at"] is not None:
        # Priced (and dated) at `target_date` -- the day the Goal was
        # actually due -- never at `missed_at`, the day a human happened
        # to click "mark missed". The failure event is the target date
        # passing unattained; `mark_missed` only records that fact, often
        # much later, and pricing at the acknowledgment date would look
        # up whatever rate/weight is in force *then* instead of the rate
        # in force when the Goal was actually due -- the same as-of-date
        # violation `fold_task_economy` avoids below by pricing a missed
        # Task's Forgone unit at `due_date`, never at `today`.
        target_on = date.fromisoformat(goal["target_date"])
        amount = price(conn, _GOAL, goal_id, target_on, False)
        return GoalEconomyFold(earned=(), forgone=(PricedEvent(_GOAL, goal_id, target_on, amount),))

    return GoalEconomyFold(earned=(), forgone=())  # Active, possibly overdue: costs zero


def fold_task_economy(conn: sqlite3.Connection, item_id: int, today: date) -> TaskEconomyFold:
    """0 or 1 earned event, 0 or 1 Forgone event, never both -- see this
    module's docstring. A dateless Task, or one not yet due, always
    folds to empty."""
    item = get_item_or_raise(conn, item_id)
    if Kind(item["kind"]) is not Kind.TASK or item["due_date"] is None:
        return TaskEconomyFold(earned=(), forgone=())

    due_date = date.fromisoformat(item["due_date"])

    if Status(item["status"]) is Status.DONE and item["completed_on"] is not None:
        completed_on = date.fromisoformat(item["completed_on"])
        due_date_set_at = (
            date.fromisoformat(item["due_date_set_at"]) if item["due_date_set_at"] else None
        )
        # LVTM-0013 D5: earns only if the due date was set on a
        # *strictly earlier* calendar day than the completion.
        if due_date_set_at is not None and due_date_set_at < completed_on:
            amount = price(conn, _TASK, item_id, completed_on, True)
            return TaskEconomyFold(earned=(PricedEvent(_TASK, item_id, completed_on, amount),), forgone=())
        return TaskEconomyFold(earned=(), forgone=())

    if Status(item["status"]) is Status.OPEN and due_date < today:
        amount = price(conn, _TASK, item_id, due_date, False)
        return TaskEconomyFold(earned=(), forgone=(PricedEvent(_TASK, item_id, due_date, amount),))

    return TaskEconomyFold(earned=(), forgone=())
