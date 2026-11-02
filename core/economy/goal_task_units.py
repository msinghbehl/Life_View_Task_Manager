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

⚠️ **LVTM-0024 fix**: the Open-and-overdue check below no longer reads
`item.due_date` (the live, current-value column) -- it walks every
due-date Version ever recorded for the Task (`core.task_due_dates`)
instead. An ordinary Supersede appends a new version rather than
overwriting the old one, so re-dating (or clearing) an already-overdue
Open Task must not make its already-CLOSED Forgone day disappear. The
walk finds the *first* version whose own due_date had already passed by
the time it stopped being in force (its own `effective_from` to the next
version's, or to `today` for the still-current version) -- that is the
one and only Forgone unit a Task can ever produce (0 or 1, never more),
and once locked in this way it stays locked through any number of later
Supersedes. Only an explicit `core.task_due_dates.correct_due_date` call
(LVTM-0025's Correction) can change it, by editing the historical version
in place rather than appending a new one.

⚠️ No wall-clock calls anywhere in this module -- `fold_task_economy`
takes `today` as an explicit parameter.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date

from core.economy.events import PricedEvent
from core.economy.price import price
from core.goals import GoalKind, get_goal_or_raise
from core.items import Kind, Status, get_item_or_raise
from core.task_due_dates import due_date_versions_for
from core.economy.xp_rates import EconomyEntityKind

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


def _locked_in_forgone_due_date(
    conn: sqlite3.Connection, item_id: int, today: date
) -> date | None:
    """The due date this still-Open Task first became overdue under, or
    `None` if it never has -- walking every due-date Version ever
    recorded (`core.task_due_dates`), oldest first, rather than reading
    `item.due_date` (LVTM-0024; see this module's docstring).

    Version `i` was in force from its own `effective_from` up to the
    next version's (or up to `today`, for the still-current version).
    If its own `due_date` had already passed by the *end* of that window,
    the Task was overdue under it -- and since a Task produces at most
    one Forgone unit ever, the first version to satisfy this locks in
    the answer; later Supersedes (which only ever start a new window
    *after* this one closed) cannot undo it. A version recording a
    dateless state (`due_date IS NULL`) can never itself be the cause and
    is skipped."""
    versions = due_date_versions_for(conn, item_id)
    for i, version in enumerate(versions):
        raw_due_date = version["due_date"]
        if raw_due_date is None:
            continue
        due_date = date.fromisoformat(raw_due_date)
        window_end = (
            date.fromisoformat(versions[i + 1]["effective_from"])
            if i + 1 < len(versions)
            else today
        )
        if due_date < window_end:
            return due_date
    return None


def fold_task_economy(conn: sqlite3.Connection, item_id: int, today: date) -> TaskEconomyFold:
    """0 or 1 earned event, 0 or 1 Forgone event, never both -- see this
    module's docstring. A dateless Task, or one not yet due, always
    folds to empty."""
    item = get_item_or_raise(conn, item_id)
    if Kind(item["kind"]) is not Kind.TASK:
        return TaskEconomyFold(earned=(), forgone=())

    if (
        Status(item["status"]) is Status.DONE
        and item["due_date"] is not None
        and item["completed_on"] is not None
    ):
        completed_on = date.fromisoformat(item["completed_on"])
        due_date_set_at = (
            date.fromisoformat(item["due_date_set_at"]) if item["due_date_set_at"] else None
        )
        # LVTM-0013 D5: earns only if the due date was set on a
        # *strictly earlier* calendar day than the completion. Reads the
        # plain `due_date_set_at` column, never versioned (LVTM-0026:
        # this is a numerator-side event fact, and a Done Task's
        # due_date can never change again anyway -- `set_due_date`
        # requires `Open`).
        if due_date_set_at is not None and due_date_set_at < completed_on:
            amount = price(conn, _TASK, item_id, completed_on, True)
            return TaskEconomyFold(earned=(PricedEvent(_TASK, item_id, completed_on, amount),), forgone=())
        return TaskEconomyFold(earned=(), forgone=())

    if Status(item["status"]) is Status.OPEN:
        locked_in = _locked_in_forgone_due_date(conn, item_id, today)
        if locked_in is not None:
            amount = price(conn, _TASK, item_id, locked_in, False)
            return TaskEconomyFold(earned=(), forgone=(PricedEvent(_TASK, item_id, locked_in, amount),))

    return TaskEconomyFold(earned=(), forgone=())
