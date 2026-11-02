"""A Task's due-date Version side-table (LVTM-0024; migration
`0017_task_due_date_version.sql`) -- the fix for a reproduced correctness
bug: `item.due_date` decides whether a period was due at all (CLAUDE.md
names this exact field alongside `Habit.state`/`Allowance.active`), so
LVTM-0024's own test ("does `mark(day) = satisfied/required` read it?")
applies to it exactly as it already applies to a Habit's schedule
(`core.habits`) or an Allowance's bound (`core.allowances`). This module
is that mirror -- read both of those modules' docstrings first, since
everything here follows their shape deliberately.

⚠️ **One genuine difference from Habit/Allowance, driving most of this
module's shape:** a Habit/Allowance always has a real first Version from
the moment it exists. A Task is dateless by default and most Tasks never
receive a due date at all, so this table's first row for a given Item can
appear at `core.items.create_item` time (a due date given at capture) or
at the first-ever `core.items.set_due_date` call (a due date added
later), whichever happens first -- or never.

⚠️ **`item.due_date`/`item.due_date_set_at` stay as plain, denormalized
"current value" columns** -- deliberately, unlike Habit/Allowance, which
have no such convenience column at all (there is no `habit.schedule` or
`allowance.bound` mirroring their own version tables). Every LIVE read
that needs "what is this Task due on *right now*" --
`notifier_ops.reminder`'s Reminder scan, `api_routes.widgets.lists`'
filtered list, `core.items.list_open_loop`, `notifier_ops.facts
.day_ahead_line` -- must see an edit the instant it is made: a Reminder
that waited until tomorrow to notice a just-snoozed due date would simply
never fire on time. `_sync_current_columns` below is the one place those
two columns are written from this module, keeping them in lockstep with
whichever version is most recently recorded, regardless of that version's
own `effective_from`. Only `core.economy.goal_task_units
.fold_task_economy` and `core.economy.heatmap._dated_tasks_due_on` -- the two
CLOSED-period folds -- are forbidden from reading `item.due_date`
directly; both resolve through `resolve_due_date_as_of` instead.

⚠️ No wall-clock calls anywhere in this module -- every function that
needs "today" takes it as an explicit `today: date` parameter.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.coaching_regen_queue import queue_regeneration_if_needed
from core.repair_hooks import on_correction
from core.versions import next_day_boundary, resolve_as_of


def due_date_versions_for(conn: sqlite3.Connection, item_id: int) -> list[sqlite3.Row]:
    """Every due-date Version ever recorded for this Item, oldest first.
    Empty for an Item that has never had a due date -- unlike
    `core.habits.schedule_versions_for`/`core.allowances
    .bound_versions_for`, which always return at least one row, this can
    legitimately return `[]` (see this module's docstring)."""
    return conn.execute(
        "SELECT * FROM task_due_date_version WHERE item_id = ? ORDER BY effective_from, id",
        (item_id,),
    ).fetchall()


def resolve_due_date_as_of(conn: sqlite3.Connection, item_id: int, as_of: date) -> date | None:
    """The due_date in force on `as_of` -- via `resolve_as_of`, never
    as-of-now (LVTM-0024). The one choke point `core.economy.heatmap
    ._dated_tasks_due_on` and `core.economy.goal_task_units
    .fold_task_economy` both resolve a CLOSED day's due-dateness through,
    instead of reading `item.due_date` -- the live, current-value column
    -- directly.

    Returns `None` in two different cases the caller cannot tell apart
    from this return value alone: the Item had not yet had a due date
    established as of `as_of` (no version qualifies), or the version in
    force on `as_of` itself records a dateless state. Neither is ever
    "due on `as_of`", which is all either caller ever asks."""
    versions = due_date_versions_for(conn, item_id)
    if not versions:
        return None
    try:
        version = resolve_as_of(versions, as_of)
    except ValueError:
        # No version had been established yet as of this date -- e.g. a
        # due date recorded in the past but a Correction/backfill anomaly
        # aside, this should not arise given how effective_from is always
        # floored at-or-before its own due_date (see
        # `establish_or_supersede_due_date`'s docstring) -- kept as a
        # defensive `None` rather than letting the ValueError propagate,
        # matching this function's contract of "not due, as far as we
        # know" for anything short of a definite match.
        return None
    raw = version["due_date"]
    return date.fromisoformat(raw) if raw is not None else None


def all_item_ids_with_any_due_date_version(conn: sqlite3.Connection) -> list[int]:
    """Every Item id that has *ever* had a due date recorded, even one
    now cleared back to dateless. Replaces a plain `WHERE due_date IS NOT
    NULL` over the live column (LVTM-0024): reading the *current* column
    would silently drop a Task whose overdue due date was later cleared,
    losing its already-locked-in Forgone unit / heatmap Mark exactly the
    way postponing one did -- the same bug, via a different edit."""
    return [
        r["item_id"]
        for r in conn.execute(
            "SELECT DISTINCT item_id FROM task_due_date_version ORDER BY item_id"
        ).fetchall()
    ]


def _sync_current_columns(
    conn: sqlite3.Connection, item_id: int, due_date: str | None, due_date_set_at: str | None
) -> None:
    """The one place `item.due_date`/`item.due_date_set_at` are written
    from this module -- see this module's docstring for why they stay as
    plain, denormalized "current value" columns rather than being
    removed in favour of the version table alone."""
    conn.execute(
        "UPDATE item SET due_date = ?, due_date_set_at = ? WHERE id = ?",
        (due_date, due_date_set_at, item_id),
    )


def establish_due_date_at_creation(
    conn: sqlite3.Connection,
    item_id: int,
    due_date: str,
    due_date_set_at: str | None,
) -> None:
    """The very first due-date Version, inserted directly by
    `core.items.create_item` when an Item is captured *with* a due date
    already. An establishment, exactly like `create_habit`/
    `create_allowance`'s first Version -- there is no previously-in-force
    value here for a same-day change to erase, so it lands at
    `min(the day the fact was recorded, due_date)` rather than
    `next_day_boundary`. The `min` is what makes a Task captured with an
    already-past due date (an ordinary "pay rent, was due last week"
    Telegram capture) register as overdue immediately rather than never:
    without it, an `effective_from` later than `due_date` would mean
    `resolve_as_of` never finds this version when asked about its own due
    date.

    `due_date_set_at` is `None` exactly when the caller relies on
    `create_item`'s own wall-clock default for that column -- computed
    here via the identical SQL `MIN(?, strftime('%Y-%m-%d', 'now'))`
    expression `create_item` already uses for `due_date_set_at` itself,
    so this stays inside the one wall-clock exception that function's own
    docstring documents, rather than adding a second, Python-side
    `date.today()` call this module's own convention otherwise bans.
    """
    if due_date_set_at is not None:
        effective_from = min(due_date_set_at, due_date)
        conn.execute(
            "INSERT INTO task_due_date_version (item_id, due_date, effective_from) "
            "VALUES (?, ?, ?)",
            (item_id, due_date, effective_from),
        )
    else:
        conn.execute(
            "INSERT INTO task_due_date_version (item_id, due_date, effective_from) "
            "VALUES (?, ?, MIN(?, strftime('%Y-%m-%d', 'now')))",
            (item_id, due_date, due_date),
        )


def establish_or_supersede_due_date(
    conn: sqlite3.Connection,
    item_id: int,
    new_due_date: str | None,
    today: date,
    *,
    due_date_set_at: date | None = None,
) -> None:
    """Append a due-date Version -- the ordinary edit (LVTM-0025), called
    by `core.items.set_due_date`. Requires the Item to be `Open`, exactly
    like the function it backs.

    Two shapes, chosen by whether the Item has ever had a due date
    before:

    - **First-ever due date** (no existing version, `new_due_date` is
      real): an establishment, landing at `min(today, new_due_date)` for
      the identical reason `establish_due_date_at_creation` does -- there
      is no previously-in-force value for a same-day change to erase.
    - **Every subsequent edit**, whatever the new value (including
      clearing back to dateless): an ordinary Supersede, landing at
      `next_day_boundary(today)` -- `due_date` divides into days, so this
      mirrors `core.allowances.supersede_bound` exactly (LVTM-0024). This
      is the boundary that keeps a CLOSED day's Forgone/Mark from being
      erased by a later re-date or clear -- the bug this module exists to
      fix.

    Setting `new_due_date` to `None` when the Item has never had one is a
    pure no-op: nothing has ever been recorded, so there is nothing to
    version and no version row is inserted.

    `item.due_date`/`item.due_date_set_at` are synced immediately in
    either shape -- see `_sync_current_columns`.
    """
    from core.items import Status, get_item_or_raise

    row = get_item_or_raise(conn, item_id)
    status = Status(row["status"])
    if status is not Status.OPEN:
        raise ValueError(
            f"item {item_id} is {status.value}, not Open -- its due_date can no "
            "longer be changed"
        )

    versions = due_date_versions_for(conn, item_id)
    if not versions and new_due_date is None:
        return  # already dateless, staying dateless -- nothing to record

    if not versions:
        effective_from = min(today, date.fromisoformat(new_due_date))
    else:
        effective_from = next_day_boundary(today)

    conn.execute(
        "INSERT INTO task_due_date_version (item_id, due_date, effective_from) "
        "VALUES (?, ?, ?)",
        (item_id, new_due_date, effective_from.isoformat()),
    )

    if new_due_date is None:
        set_at = None
    elif due_date_set_at is not None:
        set_at = due_date_set_at.isoformat()
    else:
        set_at = today.isoformat()
    _sync_current_columns(conn, item_id, new_due_date, set_at)
    conn.commit()


def correct_due_date(
    conn: sqlite3.Connection,
    item_id: int,
    version_id: int,
    new_due_date: str | None,
    today: date,
) -> None:
    """Edit a due-date Version **in place** -- the Task's Correction
    (LVTM-0025): asserting the recorded due date was never what it says,
    not merely retuning it going forward. May change a CLOSED period's
    Forgone verdict or heatmap Mark, which is the entire point -- unlike
    an ordinary Supersede, which `establish_or_supersede_due_date`'s
    day-boundary protects from doing exactly that.

    Deliberately has **no status gate** (no `Status.OPEN` requirement,
    unlike `establish_or_supersede_due_date`) -- mirrors
    `core.allowances.correct_bound`/`core.habits.correct_schedule`,
    neither of which checks the parent entity is still live: a Correction
    fixes the historical record regardless of the Task's current
    lifecycle state.

    If `version_id` is the Item's current (most recently recorded)
    version, also re-syncs `item.due_date`/`item.due_date_set_at` to the
    corrected value -- correcting an older, superseded version leaves the
    live columns untouched, since they already correctly reflect whatever
    the actual latest version says.

    ⚠️ Ticket 26/30 wiring: this is the one place `resolve_due_date_as_of`
    consumers can shift a Task's Forgone month (`_locked_in_forgone_due_date`),
    and -- a narrower, easy-to-miss case -- can also flip an already-Done
    Task's earned/not-earned verdict, since correcting the Item's
    *current* version resyncs `item.due_date_set_at` to `today` via
    `_sync_current_columns` above, which can move it to the wrong side of
    `completed_on` in `core.economy.goal_task_units.fold_task_economy`'s
    "due date set on a strictly earlier day" earn test. Both the OLD and
    NEW due_date's months are queued (never just one), since either can
    be the one a fold event was priced into; `core.repair_hooks
    .on_correction` runs the (single, not doubled) xp_high_water re-fold
    against whichever of the two is real, falling back to `today` only
    when the Task has never had any due date at all."""
    versions = due_date_versions_for(conn, item_id)
    version = next((v for v in versions if v["id"] == version_id), None)
    if version is None:
        raise ValueError(f"due-date version id={version_id} not found for item {item_id}")

    old_due_date = date.fromisoformat(version["due_date"]) if version["due_date"] else None

    conn.execute(
        "UPDATE task_due_date_version SET due_date = ? WHERE id = ?",
        (new_due_date, version_id),
    )

    if versions[-1]["id"] == version_id:
        due_date_set_at = today.isoformat() if new_due_date is not None else None
        _sync_current_columns(conn, item_id, new_due_date, due_date_set_at)
    conn.commit()

    new_due_date_obj = date.fromisoformat(new_due_date) if new_due_date is not None else None
    primary_date = new_due_date_obj or old_due_date or today
    on_correction(conn, today, primary_date)
    if old_due_date is not None and old_due_date != primary_date:
        queue_regeneration_if_needed(conn, old_due_date)
