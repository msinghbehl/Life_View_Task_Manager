"""Item capture and lifecycle (ticket 23; CONTEXT.md "Captured things").

Every Item is exactly one of `Task` (will do), `Idea` (might do) or `Note`
(just know). A Task moves `Open -> Done` and nothing else; any Item may
become `Promoted` (linked to what it became, never rewritten — see
`core.promote`) or `Deleted` (soft-delete — the row stays, LVTM-0002).
An **Open Loop** is not a stored thing at all — `list_open_loop` is a
plain query over dateless Open Tasks.

Promote itself (the transition between Idea/Task/Goal/Habit) lives in
`core.promote`, kept separate because it is the one function phases 3,
4 and 8 will call directly once Goal and Habit tables exist.

⚠️ **Phase 5 (ticket 26) touch, additive and backward-compatible.**
`complete_task` and `create_item`/`set_due_date` gained two plain,
nullable date columns -- `item.completed_on` and `item.due_date_set_at`
(migration `0006_item_economy_dates.sql`) -- because the XP economy
cannot price "a dated Task completed" without knowing *when* it was
completed, nor apply LVTM-0013 D5's "due date set on an earlier day"
earn rule without knowing *when* `due_date` was last written. Every
signature stays backward-compatible: the new parameters are
keyword-only with a default that reproduces the old behaviour (the
column is populated from the real wall clock via `strftime('now')`,
exactly the way `deleted_at`/`voided_at` already are elsewhere in this
schema) so every one of phase 2's ~30 existing call sites keeps working
unchanged. A caller that needs a deterministic date -- every test in
`core.economy_*` -- passes it explicitly instead, which is what the
project's "no wall-clock calls" convention asks for everywhere a
*business* date matters.

Neither column is a Version side-table: LVTM-0026's own "for the next
engineer" note is explicit that LVTM-0024's versioning test governs the
*denominator* (`required`), not the numerator (`satisfied`) -- "a Task
completes once", so a plain event-record column is correct here, the
same argument that keeps `goal.achieved_at` a plain column too.

⚠️ **`item.due_date` itself IS a Version side-table field -- see
`core/task_due_dates.py`.** Unlike the two columns above, `due_date`
decides whether a period was due at all (LVTM-0024), so `create_item`/
`set_due_date` delegate the actual write to that module rather than
touching `item.due_date` themselves. The column stays on this table as
a live "current value" mirror kept in sync by that module, so every
read here and elsewhere keeps working unchanged.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from enum import Enum

from core.areas import get_area, validate_area_id
from core.repair_hooks import on_backfill
from core.sources import Source

# No import-time registration needed here: `retire_area`/`merge_areas`
# discover `item` as an area-bearing table directly from the schema
# (`core.areas._discover_area_bearing_tables`), since the `item` table's
# own `area_id` column is enough — see that function's docstring for why
# a Python-level registry was rejected.


class Kind(Enum):
    """What a captured Item *is*. The load-bearing split (CONTEXT.md):
    Task = will do, Idea = might do, Note = just know."""

    TASK = "Task"
    IDEA = "Idea"
    NOTE = "Note"


class Status(Enum):
    """An Item's lifecycle stage. A Task alone ever reaches `DONE`; any
    Item may reach `PROMOTED` or `DELETED`."""

    OPEN = "Open"
    DONE = "Done"
    PROMOTED = "Promoted"
    DELETED = "Deleted"


def normalize_due_date(due_date: date | str | None) -> str | None:
    """Turn a `date`, an ISO date string, or `None` into the ISO string
    (or `None`) the `item.due_date` column stores. Raises `ValueError`
    for a string that isn't a real ISO date, and `TypeError` for
    anything else — never silently coerces garbage.

    Public (not a leading-underscore helper): both `create_item` and
    `set_due_date` call it before handing the normalized string on to
    `core.task_due_dates`, which stores and versions ISO strings only."""
    if due_date is None:
        return None
    if isinstance(due_date, date):
        return due_date.isoformat()
    if isinstance(due_date, str):
        date.fromisoformat(due_date)  # raises ValueError if not real
        return due_date
    raise TypeError(
        f"due_date must be a date, an ISO date string, or None, got "
        f"{type(due_date).__name__}"
    )


def _validate_area_reference(
    conn: sqlite3.Connection, area_id: int | None, *, allow_unsorted: bool
) -> None:
    """The one choke point every Item write calls before storing an
    `area_id`. Delegates to `core.areas.validate_area_id` for the
    hand-facing (strict) path; the machine path still requires a real,
    live Area — it is only Unsorted itself that becomes acceptable."""
    if area_id is None:
        raise ValueError("Item area_id is required — every Item needs exactly one Area")

    if allow_unsorted:
        row = get_area(conn, area_id)
        if row is None or row["deleted_at"] is not None:
            raise ValueError(f"Area id={area_id} does not exist or has been retired")
    else:
        validate_area_id(conn, area_id)


def create_item(
    conn: sqlite3.Connection,
    kind: Kind,
    body: str,
    area_id: int | None,
    due_date: date | str | None = None,
    *,
    source: Source,
    allow_unsorted: bool = False,
    due_date_set_at: date | None = None,
) -> int:
    """Create a new Open Item. Returns its id.

    `area_id` is validated through `validate_area_id` by default — the
    single choke point that keeps Unsorted unwritable by hand
    (LVTM-0003). `allow_unsorted` defaults to `False` deliberately, so a
    future caller can never inherit permission to write Unsorted by
    accident; the one path allowed to pass `True` is
    `create_item_from_classifier`, named distinctly so a hand-facing
    caller has no reason to ever reach for it.

    ⚠️ Phase 5 addition, additive only: when `due_date` is given,
    `item.due_date_set_at` records the day the field was written --
    `due_date_set_at` itself if the caller supplies one (deterministic
    tests), else today's real date (`strftime('now')`, matching
    `created_at`'s own convention). Left `NULL` when no `due_date` is
    given, since there is then nothing to have "set".

    ⚠️ **LVTM-0024 addition**: when `due_date` is given, this also
    inserts that Task's *first* due-date Version (see
    `core.task_due_dates.establish_due_date_at_creation`), so the due
    date survives a later `set_due_date` re-date or clear unchanged.
    """
    body = body.strip()
    if not body:
        raise ValueError("Item body must not be empty")

    _validate_area_reference(conn, area_id, allow_unsorted=allow_unsorted)
    due_date_str = normalize_due_date(due_date)

    if due_date_str is None:
        cursor = conn.execute(
            "INSERT INTO item (kind, body, area_id, status, due_date, due_date_set_at, source) "
            "VALUES (?, ?, ?, ?, ?, NULL, ?)",
            (kind.value, body, area_id, Status.OPEN.value, due_date_str, source.value),
        )
    elif due_date_set_at is not None:
        cursor = conn.execute(
            "INSERT INTO item (kind, body, area_id, status, due_date, due_date_set_at, source) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (kind.value, body, area_id, Status.OPEN.value, due_date_str,
             due_date_set_at.isoformat(), source.value),
        )
    else:
        cursor = conn.execute(
            "INSERT INTO item (kind, body, area_id, status, due_date, due_date_set_at, source) "
            "VALUES (?, ?, ?, ?, ?, strftime('%Y-%m-%d', 'now'), ?)",
            (kind.value, body, area_id, Status.OPEN.value, due_date_str, source.value),
        )
    if cursor.lastrowid is None:
        raise RuntimeError("INSERT into item did not produce a row id")
    item_id = cursor.lastrowid

    if due_date_str is not None:
        from core.task_due_dates import establish_due_date_at_creation

        establish_due_date_at_creation(
            conn,
            item_id,
            due_date_str,
            due_date_set_at.isoformat() if due_date_set_at is not None else None,
        )
    conn.commit()
    return item_id


def create_item_from_classifier(
    conn: sqlite3.Connection,
    kind: Kind,
    body: str,
    area_id: int | None,
    due_date: date | str | None = None,
) -> int:
    """The one machine write path allowed to land an Item on Unsorted
    (phase 8's classifier). Everything else — every hand-facing create
    or edit path — must go through `create_item`'s strict default.

    Hard-codes `source=Source.BOT` rather than taking it as a parameter:
    the classifier is the only thing that calls this, so a `source`
    argument here could only ever be passed the same value or a wrong
    one (ticket 58)."""
    return create_item(
        conn, kind, body, area_id, due_date,
        source=Source.BOT, allow_unsorted=True,
    )


def get_item(conn: sqlite3.Connection, item_id: int) -> sqlite3.Row | None:
    """The Item row for `item_id`, live or soft-deleted, or `None`.
    Mirrors `core.areas.get_area`: soft-delete never removes a row, so a
    Deleted or Promoted Item stays fetchable here even after it drops
    out of `item_live`."""
    return conn.execute("SELECT * FROM item WHERE id = ?", (item_id,)).fetchone()


def get_item_or_raise(conn: sqlite3.Connection, item_id: int) -> sqlite3.Row:
    row = get_item(conn, item_id)
    if row is None:
        raise ValueError(f"Item id={item_id} does not exist")
    return row


def set_due_date(
    conn: sqlite3.Connection,
    item_id: int,
    due_date: date | str | None,
    today: date,
    *,
    due_date_set_at: date | None = None,
) -> None:
    """Set or clear an Open Item's `due_date` — the Task's Supersede
    (LVTM-0025), and the ordinary edit.

    Not one of the named lifecycle functions in ticket 23, but needed so
    "a Task's due_date moves it out of/into the Open Loop with no other
    write" (the ticket's own Open Loop test) is demonstrable through the
    public API instead of a raw SQL `UPDATE` reaching around it.

    Requires status `Open`, matching every other mutator in this module
    (`complete_task`, `promote`) — a Deleted or Promoted Item's record is
    closed, and rewriting its due_date afterwards would be an unannounced
    edit to a record that is supposed to be settled.

    ⚠️ **LVTM-0024 addition**: this now delegates to `core.task_due_dates
    .establish_or_supersede_due_date`, which appends a due-date Version
    instead of overwriting `item.due_date` in place — a plain `UPDATE`
    here let an ordinary, fully-legal re-date silently erase an
    already-CLOSED day's Forgone XP and heatmap Mark. `today` is
    therefore now required (this module bans wall-clock calls for a real
    business date); there is no production caller yet, so this is a
    clean signature change, not a breaking one. `item.due_date`/
    `due_date_set_at` are still updated immediately, so every existing
    read of them (`list_open_loop` included) keeps working unchanged.

    A separate act, `core.task_due_dates.correct_due_date`, exists for
    "the past was different" (LVTM-0025's Correction) — never inferred
    from the size of this call's change, always a distinct function.
    """
    from core.task_due_dates import establish_or_supersede_due_date

    normalized = normalize_due_date(due_date)
    establish_or_supersede_due_date(
        conn, item_id, normalized, today, due_date_set_at=due_date_set_at
    )


def complete_task(
    conn: sqlite3.Connection, item_id: int, *, completed_on: date | None = None
) -> None:
    """Move a Task `Open -> Done`. Refuses any other kind (Idea/Note
    never reach Done) and any other starting status.

    ⚠️ Phase 5 addition, additive only: stamps `item.completed_on` --
    `completed_on` if the caller supplies one (deterministic tests,
    and any future backdated-completion caller), else today's real date
    (`strftime('now')`). LVTM-0026 named this column's absence a "gap":
    a Task flips a field and no shipped ticket ever said when.

    ⚠️ Ticket 26/30 wiring: also calls `core.repair_hooks.on_backfill`
    (`advance_xp_high_water` -- may only rise -- plus a coaching-note
    regeneration queued for whichever month `completed_on` falls in).
    There is no distinct "the real current date" parameter here (unlike
    `core.habit_log.log_completion`'s `completed_on`/`today` pair) --
    `completed_on` itself (real or resolved from the wall clock above) is
    used for both purposes, which is safe: `advance_xp_high_water` only
    ever takes `max(stored, fresh)`, so folding as of a date no later
    than the true "today" can only under-advance, never wrongly lower,
    the stored peak -- `core.economy_level.level`'s own self-healing read
    catches up regardless the next time anything asks."""
    row = get_item_or_raise(conn, item_id)
    kind = Kind(row["kind"])
    status = Status(row["status"])

    if kind is not Kind.TASK:
        raise ValueError(f"only a Task can be completed; item {item_id} is a {kind.value}")
    if status is not Status.OPEN:
        raise ValueError(
            f"item {item_id} is {status.value}, not Open — cannot complete"
        )

    if completed_on is not None:
        conn.execute(
            "UPDATE item SET status = ?, completed_on = ? WHERE id = ?",
            (Status.DONE.value, completed_on.isoformat(), item_id),
        )
        resolved_completed_on = completed_on
    else:
        conn.execute(
            "UPDATE item SET status = ?, completed_on = strftime('%Y-%m-%d', 'now') "
            "WHERE id = ?",
            (Status.DONE.value, item_id),
        )
        resolved_completed_on = date.fromisoformat(
            conn.execute(
                "SELECT completed_on FROM item WHERE id = ?", (item_id,)
            ).fetchone()["completed_on"]
        )
    conn.commit()

    on_backfill(conn, resolved_completed_on, resolved_completed_on)


def delete_item(conn: sqlite3.Connection, item_id: int) -> None:
    """Soft-delete any Item, of any kind or status. The row is never
    removed (LVTM-0002) — it flips to status `Deleted` and gains a
    `deleted_at` timestamp; every other column, including an existing
    Promote link, is left untouched.

    Deleting an already-deleted Item raises rather than silently
    no-op'ing, so a caller cannot lose track of a double-delete bug. A
    Deleted item is not re-actioned by any other function here — none of
    `complete_task` or `promote` accept a `Deleted` starting status.
    """
    row = get_item_or_raise(conn, item_id)
    if Status(row["status"]) is Status.DELETED:
        raise ValueError(f"item {item_id} is already Deleted")

    conn.execute(
        "UPDATE item SET status = ?, "
        "deleted_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
        (Status.DELETED.value, item_id),
    )
    conn.commit()


def list_open_loop(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Dateless Open Tasks, oldest-created-first — the **Open Loop**
    (CONTEXT.md). Purely a query: there is no `is_open_loop` column and
    nothing to backfill. Setting or clearing a Task's `due_date` alone
    moves it out of or back into this result."""
    return conn.execute(
        "SELECT * FROM item_live WHERE kind = ? AND status = ? "
        "AND due_date IS NULL ORDER BY created_at ASC, id ASC",
        (Kind.TASK.value, Status.OPEN.value),
    ).fetchall()


def count_unsorted_items(conn: sqlite3.Connection) -> int:
    """How many live Items currently sit in Unsorted, still needing
    triage (phase 7's Today inbox row).

    Counts `Open` items only: a Done, Promoted or Deleted Item filed
    under Unsorted has already been acted on and no longer represents
    something waiting to be re-filed, even though its `area_id` still
    points at Unsorted.
    """
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM item_live "
        "JOIN area ON area.id = item_live.area_id "
        "WHERE area.is_unsorted = 1 AND item_live.status = ?",
        (Status.OPEN.value,),
    ).fetchone()
    return int(row["n"])
