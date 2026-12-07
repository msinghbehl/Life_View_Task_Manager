"""Goal links (Task/Habit/Allowance <-> Goal), the progress ladder, and
`pace` (ticket 25; CONTEXT.md; LVTM-0011, LVTM-0019).

Split out of `core.goals` purely to keep each file under this project's
~300-line convention -- see `core.goals`' module docstring for the
sibling-module map. Nothing here stores a percentage or a "stalled"/
"overdue" flag (LVTM-0006); every read folds `goal_link` and
`core.goal_readings` fresh.

⚠️ No wall-clock calls anywhere in this module -- every function that
needs "today" takes it as an explicit `today` parameter.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date
from enum import Enum
from fractions import Fraction

from core.goal_readings import current_value, progress
from core.goals import GoalKind, get_goal_or_raise, get_live_goal_or_raise


class NotLinkableError(ValueError):
    """The entity exists but is the wrong sort of thing (an Idea or Note
    named as a Task). A distinct type so the route answers 400, not 404."""


class AlreadyLinkedError(ValueError):
    """The pair is already live-linked. A distinct type so a caller can
    answer 409 rather than guess from the message."""


class NotLinkedError(ValueError):
    """There is no live link to remove."""


class LinkedKind(Enum):
    """What a `goal_link` row's `entity_id` names -- a Task (an `item`
    row of `core.items.Kind.TASK`), a Habit, or an Allowance
    (CONTEXT.md, LVTM-0019)."""

    TASK = "task"
    HABIT = "habit"
    ALLOWANCE = "allowance"


class ProgressRung(Enum):
    """Which rung of LVTM-0011's progress ladder a Goal resolved to,
    top-down, first match wins: its numeric measure, else the share of
    its linked Tasks that are Done, else plain Active/Achieved."""

    MEASURE = "measure"
    TASK_SHARE = "task_share"
    PLAIN = "plain"


@dataclass(frozen=True)
class GoalProgress:
    """The ladder's resolved rung plus a fraction, where one exists.
    `fraction` is `None` only for `PLAIN` -- that rung has no percentage,
    only `core.goals.goal_status`'s Active/Achieved/Missed."""

    rung: ProgressRung
    fraction: Fraction | None


# ---------------------------------------------------------------------------
# Links -- Task/Habit/Allowance <-> Goal, many-to-many
# ---------------------------------------------------------------------------


def _validate_linked_entity_exists(
    conn: sqlite3.Connection, entity_kind: LinkedKind, entity_id: int
) -> None:
    """Imported locally, not at module scope, so `core.goals`/
    `core.goal_readings` never need to know about Items/Habits/
    Allowances at all."""
    if entity_kind is LinkedKind.TASK:
        from core.items import Kind, Status, get_item_or_raise

        item = get_item_or_raise(conn, entity_id)
        if item["kind"] != Kind.TASK.value:
            raise NotLinkableError(f"item {entity_id} is a {item['kind']}, not a Task")
        # ⚠️ Done is linkable (it still serves the Goal); Deleted/Promoted are gone.
        if item["status"] not in (Status.OPEN.value, Status.DONE.value):
            raise ValueError(f"Task id={entity_id} is {item['status']}")
    elif entity_kind is LinkedKind.HABIT:
        from core.habits import get_live_habit_or_raise

        get_live_habit_or_raise(conn, entity_id)
    else:
        from core.allowances import get_live_allowance_or_raise

        get_live_allowance_or_raise(conn, entity_id)


def link_to_goal(
    conn: sqlite3.Connection, goal_id: int, entity_kind: LinkedKind, entity_id: int
) -> int:
    """Link a Task, Habit or Allowance to a Goal (many-to-many,
    LVTM-0019) -- "what serves it", never feeding the progress
    percentage for a Habit or Allowance link (only a Task link can, and
    only at the Task-share rung)."""
    get_live_goal_or_raise(conn, goal_id)
    _validate_linked_entity_exists(conn, entity_kind, entity_id)

    existing = conn.execute(
        "SELECT id FROM goal_link_live WHERE goal_id = ? AND entity_kind = ? AND entity_id = ?",
        (goal_id, entity_kind.value, entity_id),
    ).fetchone()
    if existing is not None:
        raise AlreadyLinkedError(
            f"{entity_kind.value} id={entity_id} is already linked to goal {goal_id}"
        )

    cursor = conn.execute(
        "INSERT INTO goal_link (goal_id, entity_kind, entity_id) VALUES (?, ?, ?)",
        (goal_id, entity_kind.value, entity_id),
    )
    link_id = cursor.lastrowid
    if link_id is None:
        raise RuntimeError("INSERT into goal_link did not produce a row id")
    conn.commit()
    return link_id


def unlink_from_goal(
    conn: sqlite3.Connection, goal_id: int, entity_kind: LinkedKind, entity_id: int
) -> None:
    """Soft-delete the live link (LVTM-0002); the tombstone keeps
    `created_at` and a later `link_to_goal` inserts a fresh row.

    ⚠️ The timestamp is written by SQLite, not read from a clock here --
    this module takes no wall-clock reads."""
    cursor = conn.execute(
        "UPDATE goal_link SET deleted_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') "
        "WHERE goal_id = ? AND entity_kind = ? AND entity_id = ? AND deleted_at IS NULL",
        (goal_id, entity_kind.value, entity_id),
    )
    if cursor.rowcount == 0:
        raise NotLinkedError(
            f"{entity_kind.value} id={entity_id} is not linked to goal {goal_id}"
        )
    conn.commit()


def linked_entity_ids(
    conn: sqlite3.Connection, goal_id: int, entity_kind: LinkedKind
) -> list[int]:
    rows = conn.execute(
        "SELECT entity_id FROM goal_link_live WHERE goal_id = ? AND entity_kind = ? "
        "ORDER BY id",
        (goal_id, entity_kind.value),
    ).fetchall()
    return [int(r["entity_id"]) for r in rows]


# ---------------------------------------------------------------------------
# The progress ladder (LVTM-0011) -- measure > Task-share > plain
# ---------------------------------------------------------------------------


def _task_share(conn: sqlite3.Connection, task_ids: list[int]) -> Fraction:
    from core.items import Status

    done = 0
    for task_id in task_ids:
        row = conn.execute("SELECT status FROM item WHERE id = ?", (task_id,)).fetchone()
        if row is not None and row["status"] == Status.DONE.value:
            done += 1
    return Fraction(done, len(task_ids))


def progress_ladder(conn: sqlite3.Connection, goal_id: int, *, today: date) -> GoalProgress:
    """Resolves top-down, first match wins (LVTM-0011):

    1. Its numeric measure, if it has one.
    2. Else the share of its linked Tasks that are Done.
    3. Else plain Active/Achieved (`core.goals.goal_status`) -- no
       fraction at all.

    ⚠️ Habit and Allowance adherence never feed this percentage at any
    rung, even when a Goal with no measure has linked Habits and/or
    Allowances -- only a linked Task can move the Task-share rung."""
    goal = get_goal_or_raise(conn, goal_id)
    if goal["measure_kind"] is not None:
        return GoalProgress(ProgressRung.MEASURE, progress(conn, goal_id, today=today))

    task_ids = linked_entity_ids(conn, goal_id, LinkedKind.TASK)
    if task_ids:
        return GoalProgress(ProgressRung.TASK_SHARE, _task_share(conn, task_ids))

    return GoalProgress(ProgressRung.PLAIN, None)


# ---------------------------------------------------------------------------
# Pace -- Dated + Measured Goals only, steepens as you fall behind
# ---------------------------------------------------------------------------


def pace(conn: sqlite3.Connection, goal_id: int, today: date) -> Fraction | None:
    """`(target_value - current) / weeks_left`, per week -- `None` for
    an Open-ended Goal (no time left to divide by; a Review is already
    its reckoning), an unmeasured one, or a Dated Goal with zero or
    negative runway left (due today or already overdue). Recomputed
    fresh from `current_value` on every call, never cached, which is
    what makes it steepen honestly as you fall behind rather than
    staying true only on day one (LVTM-0011).

    ⚠️ `days_left <= 0` returns `None` rather than a number: with a
    negative denominator, `(target_value - current) / days_left` can
    silently flip sign and read as a healthy, plausible pace figure for
    a Goal that is actually overdue and short of target -- exactly the
    kind of formula bug this phase exists to prevent. An overdue Dated
    Goal is routed to the Achieved/Extend/Missed prompt (CONTEXT.md
    "Overdue"), not a weekly pace figure."""
    goal = get_goal_or_raise(conn, goal_id)
    if GoalKind(goal["kind"]) is not GoalKind.DATED or goal["measure_kind"] is None:
        return None

    target_date = date.fromisoformat(goal["target_date"])
    days_left = (target_date - today).days
    if days_left <= 0:
        return None

    target_value = int(goal["target_value"])
    current = current_value(conn, goal_id, today=today)
    remaining_amount = target_value - current
    return Fraction(remaining_amount * 7, days_left)
