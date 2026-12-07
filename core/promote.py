"""Promote: the transition that turns a captured Item into a real
commitment without destroying the capture (ticket 23).

The single mechanism behind the four legal transitions — Idea->Task,
Idea->Goal, Idea->Habit, Task->Habit. Never rewrites or deletes the
source Item; this is the single most important behaviour in phase 2.
Phases 3 and 4 become the only real callers for the Goal/Habit targets,
once those tables exist to actually create rows in.
"""
from __future__ import annotations

import sqlite3
from enum import Enum

from core.items import Kind, Status, get_item, get_item_or_raise


class PromotedToKind(Enum):
    """What a Promote transition's *target* can be. Distinct from `Kind`
    because Goal and Habit are never captured directly — an Item is
    promoted *into* one of these, never created with this as its kind."""

    TASK = "Task"
    GOAL = "Goal"
    HABIT = "Habit"


# The only four legal Promote transitions (ticket 23). Anything else —
# Note -> anything, Task -> Goal, Idea -> Idea, etc. — is refused.
_LEGAL_PROMOTIONS: frozenset[tuple[Kind, PromotedToKind]] = frozenset(
    {
        (Kind.IDEA, PromotedToKind.TASK),
        (Kind.IDEA, PromotedToKind.GOAL),
        (Kind.IDEA, PromotedToKind.HABIT),
        (Kind.TASK, PromotedToKind.HABIT),
    }
)


def validate_promotable_source(
    conn: sqlite3.Connection, item_id: int, target_kind: PromotedToKind
) -> None:
    """Every check `promote` makes about the SOURCE Item, split out so a
    caller can ask "would this promotion be legal?" *before* creating the
    target entity.

    ⚠️ Exists because of a real leak: `POST /entities` creates the
    Habit/Goal/Task first and links second (this module's own contract --
    "the caller is responsible for creating the target entity first"), and
    each `core` create commits internally. So a source that fails
    validation here — already Promoted, soft-deleted, or an illegal
    kind transition — used to leave a fully-committed, permanently
    orphaned entity behind on a request that returned 400. Factored out
    rather than re-implemented in the route so the two can never drift:
    `promote` below calls this same function.
    """
    row = get_item_or_raise(conn, item_id)
    source_kind = Kind(row["kind"])
    source_status = Status(row["status"])

    if source_status in (Status.PROMOTED, Status.DELETED):
        raise ValueError(
            f"item {item_id} is already {source_status.value} and cannot be "
            "promoted again"
        )

    if (source_kind, target_kind) not in _LEGAL_PROMOTIONS:
        raise ValueError(
            f"{source_kind.value} -> {target_kind.value} is not a legal "
            "Promote transition"
        )


def promote(
    conn: sqlite3.Connection,
    item_id: int,
    target_kind: PromotedToKind,
    target_id: int,
) -> None:
    """The single mechanism behind all four Promote transitions:
    Idea->Task, Idea->Goal, Idea->Habit, Task->Habit.

    Never rewrites or deletes the source Item — this is the single most
    important behaviour in this phase. The source flips to status
    `Promoted` and gains a link (`promoted_to_kind`, `promoted_to_id`)
    to what it became; `body`, `kind`, `area_id` and `created_at` are
    left untouched.

    The caller is responsible for creating the target entity first (the
    web form creates a Goal/Habit/Task row, *then* calls this) — promote
    only performs the link, it never creates anything itself.

    `target_id` is an opaque int for `GOAL`/`HABIT` targets: those
    tables don't exist until phases 3-4, so there is deliberately no
    referential check against a real table yet — a documented, temporary
    looseness that phases 3 and 4 close by being the only real callers
    for those two kinds once the tables exist. A `TASK` target *is*
    checked against `item`, since that table already exists here: it
    must be a real, `Open` Task, not already claimed by another Promote
    link.
    """
    validate_promotable_source(conn, item_id, target_kind)

    if target_kind is PromotedToKind.TASK:
        if target_id == item_id:
            raise ValueError("an item cannot be promoted to itself")
        target_row = get_item(conn, target_id)
        if target_row is None:
            raise ValueError(f"promote target Task id={target_id} does not exist")
        if Kind(target_row["kind"]) is not Kind.TASK:
            raise ValueError(
                f"promote target id={target_id} is a {target_row['kind']}, not a Task"
            )
        if Status(target_row["status"]) is not Status.OPEN:
            raise ValueError(
                f"promote target Task id={target_id} is "
                f"{target_row['status']}, not Open — it cannot be the "
                "destination of a fresh promotion"
            )
        existing_claim = conn.execute(
            "SELECT id FROM item WHERE promoted_to_kind = ? AND promoted_to_id = ?",
            (PromotedToKind.TASK.value, target_id),
        ).fetchone()
        if existing_claim is not None:
            raise ValueError(
                f"promote target Task id={target_id} is already linked from "
                f"item {existing_claim['id']} — a target can only be what one "
                "source became"
            )

    conn.execute(
        "UPDATE item SET status = ?, promoted_to_kind = ?, promoted_to_id = ? "
        "WHERE id = ?",
        (Status.PROMOTED.value, target_kind.value, target_id, item_id),
    )
    conn.commit()
