"""The `view` grammar (ticket 27; CONTEXT.md "View"/"Scope"; LVTM-0010).

⚠️ **A view stores a scope and nothing else** -- no widget list, no
widget order, no widget ids, ever. Every widget resolves itself from the
scope at request time (the API layer, `api/`, is what does that
resolving; this module only stores and reads the scope itself).

A `view` row exists ONLY for a user's deliberately named/saved view --
a bookmark. An ad-hoc, never-saved scope reaching a widget endpoint
directly via query parameters (`build_scope` below) is a fully real,
working request with **no `view` row required at all** -- that is what
makes "the URL carries the whole question" true (ticket 27).

Scope = the one axis a view pins: a specific, non-empty set of Area ids,
or explicitly *all* of them. `all_areas` is a real boolean column, never
inferred from an empty `view_area` result set -- an empty set of pinned
Areas would conflate "asking about nothing" with "asking about
everything," exactly the ambiguity this whole ticket exists to remove
(see `[]` cannot say why", the ticket's own words about empty list
responses, generalised here to scope storage itself).

⚠️ No wall-clock calls anywhere in this module -- `created_at` is the one
exception, matching every other entity table's own established
convention (`area.created_at`, `habit.created_at`, ...) of stamping
creation time from the database's own clock, not a Python-level `today`
parameter threaded through for a fact that is never re-derived or
corrected later.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass

from core.areas import validate_area_id


@dataclass(frozen=True)
class Scope:
    """The one axis a view (saved or ad-hoc) pins.

    Exactly one of `all_areas` or a non-empty `area_ids` holds -- never
    both, and never neither. `area_ids` is empty iff `all_areas` is
    `True`.
    """

    all_areas: bool
    area_ids: frozenset[int]

    def __post_init__(self) -> None:
        if self.all_areas and self.area_ids:
            raise ValueError("a Scope cannot be both all_areas and pin specific area_ids")
        if not self.all_areas and not self.area_ids:
            raise ValueError("a Scope must either be all_areas or pin a non-empty area_ids")


def build_scope(
    conn: sqlite3.Connection, area_ids: Sequence[int] | None, all_areas: bool
) -> Scope:
    """Build a `Scope` from raw, possibly ad-hoc, caller-supplied
    parameters -- the one choke point both `create_view` and the widget
    endpoints (`api/scope.py`) call, so a saved view and an unsaved
    question resolve identically.

    Every named `area_id` is validated through `core.areas.validate_area_id`
    -- the same choke point every other hand-facing write already uses --
    which is what makes `Unsorted` structurally unselectable as a scope
    value anywhere in this grammar (it has no route of its own, and now it
    cannot even be named as a filter).

    Raises `ValueError` for an ambiguous or contradictory request: both
    `all_areas=True` and a non-empty `area_ids`, or neither.
    """
    if all_areas:
        if area_ids:
            raise ValueError(
                "cannot combine all_areas=True with a specific set of area_ids"
            )
        return Scope(all_areas=True, area_ids=frozenset())

    if not area_ids:
        raise ValueError(
            "a scope requires either all_areas=True or a non-empty set of "
            "area_ids -- an empty list is ambiguous and is not treated as "
            "'all Areas'"
        )

    deduped = frozenset(area_ids)
    for area_id in deduped:
        validate_area_id(conn, area_id)
    return Scope(all_areas=False, area_ids=deduped)


def create_view(
    conn: sqlite3.Connection, name: str, area_ids: Sequence[int] | None = None
) -> int:
    """Create a saved/named view -- a bookmark of a scope, nothing else.

    `area_ids=None` (the default, and the only way to ask for it) means
    "all Areas". Passing an explicit empty list is rejected rather than
    silently treated as "all" or "none" -- `[]` cannot say why, exactly
    the ambiguity this whole grammar exists to remove.

    ⚠️ If a future feature ever issues a direct `UPDATE view_area SET
    area_id = ...` (e.g. "edit one Area pin on a saved view" without
    going through `core.areas.retire_area`), read
    `migrations/0009_views.sql`'s `trg_view_area_dedupe_after_repoint`
    trigger first -- it is a blanket `AFTER UPDATE OF area_id` trigger
    scoped only by *shape* (deleting a row left colliding on
    `(view_id, area_id)`), not by *which caller* issued the UPDATE, and
    it will silently delete a legitimate sibling row for any writer that
    happens to produce that same collision, not only `retire_area`.
    """
    name = name.strip()
    if not name:
        raise ValueError("a view's name must not be empty")

    scope = build_scope(conn, area_ids, all_areas=(area_ids is None))

    with conn:
        cursor = conn.execute(
            "INSERT INTO view (name, all_areas) VALUES (?, ?)",
            (name, 1 if scope.all_areas else 0),
        )
        view_id = cursor.lastrowid
        if view_id is None:
            raise RuntimeError("INSERT into view did not produce a row id")
        for area_id in scope.area_ids:
            conn.execute(
                "INSERT INTO view_area (view_id, area_id) VALUES (?, ?)",
                (view_id, area_id),
            )
    return view_id


def get_view(conn: sqlite3.Connection, view_id: int) -> sqlite3.Row | None:
    """The view row for `view_id`, live or soft-deleted, or `None` --
    mirrors `core.areas.get_area`."""
    return conn.execute("SELECT * FROM view WHERE id = ?", (view_id,)).fetchone()


def get_live_view_or_raise(conn: sqlite3.Connection, view_id: int) -> sqlite3.Row:
    row = get_view(conn, view_id)
    if row is None or row["deleted_at"] is not None:
        raise ValueError(f"view id={view_id} does not exist or has been retired")
    return row


def list_views(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Every live, saved view, oldest first."""
    return conn.execute("SELECT * FROM view_live ORDER BY id").fetchall()


def delete_view(conn: sqlite3.Connection, view_id: int) -> None:
    """Soft-delete a saved view (LVTM-0002). Its `view_area` rows are left
    in place, untouched -- exactly like every other soft-delete in this
    schema, the row is hidden, never erased."""
    row = get_view(conn, view_id)
    if row is None:
        raise ValueError(f"view id={view_id} does not exist")
    if row["deleted_at"] is not None:
        raise ValueError(f"view id={view_id} is already deleted")
    conn.execute(
        "UPDATE view SET deleted_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
        (view_id,),
    )
    conn.commit()


def resolve_view_scope(conn: sqlite3.Connection, view_id: int) -> Scope:
    """The `Scope` a saved view resolves to right now.

    Reads `view_area` fresh on every call rather than caching anything --
    if `core.areas.retire_area` has re-pointed a row since this view was
    created, this always reflects that immediately, with nothing to
    invalidate."""
    view = get_live_view_or_raise(conn, view_id)
    if view["all_areas"]:
        return Scope(all_areas=True, area_ids=frozenset())

    rows = conn.execute(
        "SELECT DISTINCT area_id FROM view_area WHERE view_id = ?", (view_id,)
    ).fetchall()
    area_ids = frozenset(int(r["area_id"]) for r in rows)
    if not area_ids:  # pragma: no cover - defensive; create_view never leaves this state
        raise RuntimeError(f"view id={view_id} is not all_areas but has no view_area rows")
    return Scope(all_areas=False, area_ids=area_ids)
