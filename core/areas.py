"""Area reads and writes (LVTM-0003).

An Area is a record — stable id, editable label, description, `seeded`
flag — never a bare string, so it can be added, renamed and retired
without a code change. `Unsorted` ships as a seventh seeded row but is
not really an Area: it is a state of not having decided, and it must
stay reachable only from the classifier's own write path, never from a
hand-edit or an API-supplied value.

Every later phase's Item/Goal/Habit/Allowance write should validate its
incoming `area_id` through `validate_area_id` before storing it — that
one call is what keeps Unsorted unreachable by hand. Retiring or merging
an Area re-points every row that references it by discovering
area-bearing tables directly from the schema (`_discover_area_bearing_tables`)
— no later phase needs to register its table anywhere; a migration that
adds an `area_id` column is enough.
"""
from __future__ import annotations

import re
import sqlite3

_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _discover_area_bearing_tables(conn: sqlite3.Connection) -> list[tuple[str, str]]:
    """Every table (other than `area` itself) carrying an `area_id`
    column, discovered from the live schema.

    Deliberately *not* a Python-level registry that entity modules
    populate as an import-time side effect: a registry only reflects
    whichever modules happen to have been imported into the current
    process, so a standalone script that imports `core.areas` without
    (say) `core.items` would silently re-point nothing and let
    `retire_area` orphan a live row while still reporting success.
    Reading `sqlite_master`/`PRAGMA table_info` instead answers the
    question directly from the database this connection is actually
    touching, independent of what Python has imported.
    """
    table_names = [
        row["name"]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name != 'area'"
        ).fetchall()
    ]
    bearing: list[tuple[str, str]] = []
    for table in table_names:
        columns = {
            row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
        }
        if "area_id" in columns:
            bearing.append((table, "area_id"))
    return bearing


def area_bearing_tables(conn: sqlite3.Connection) -> list[tuple[str, str]]:
    """The `(table, column)` pairs a merge re-points, as `retire_area` finds them."""
    return _discover_area_bearing_tables(conn)


def list_live_areas(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Every non-retired Area, `Unsorted` included.

    Callers building a picker must filter `Unsorted` out themselves via
    `row["is_unsorted"]` — this function only enforces "never orphaned",
    not "never offered in a picker".
    """
    return conn.execute("SELECT * FROM area_live ORDER BY id").fetchall()


def get_area(conn: sqlite3.Connection, area_id: int) -> sqlite3.Row | None:
    """The Area row for `area_id`, live or retired, or `None`."""
    return conn.execute("SELECT * FROM area WHERE id = ?", (area_id,)).fetchone()


def get_unsorted_area(conn: sqlite3.Connection) -> sqlite3.Row:
    """The single live `Unsorted` row. Raises if migrations haven't run."""
    row = conn.execute("SELECT * FROM area_live WHERE is_unsorted = 1").fetchone()
    if row is None:
        raise RuntimeError("no live Unsorted Area row — have migrations been run?")
    return row


def validate_area_id(conn: sqlite3.Connection, area_id: int) -> None:
    """Raise `ValueError` unless `area_id` is a real, live, hand-writable
    Area.

    Rejects a missing id, a retired id, and Unsorted's id. This is the
    single choke point every later phase's Item/Goal/Habit/Allowance
    write must call before storing an `area_id` supplied by a human or
    an API caller. The classifier's own write path deliberately does
    *not* call this — it is the one place allowed to write Unsorted.
    """
    row = get_area(conn, area_id)
    if row is None or row["deleted_at"] is not None:
        raise ValueError(f"Area id={area_id} does not exist or has been retired")
    if row["is_unsorted"]:
        raise ValueError(
            "Unsorted is machine-reachable only and cannot be written by "
            "hand — offer a real Area instead"
        )


def create_area(conn: sqlite3.Connection, label: str, description: str) -> int:
    """Create a new, non-seeded, non-Unsorted Area. Returns its id.

    `description` is required and non-decorative — it is injected into
    the classifier prompt at runtime (LVTM-0003), which is what lets a
    newly invented Area receive Items with no code change.
    """
    label = label.strip()
    description = description.strip()
    if not label:
        raise ValueError("Area label must not be empty")
    if not description:
        raise ValueError(
            "Area description must not be empty — it is injected into the "
            "classifier prompt at runtime (LVTM-0003)"
        )
    cursor = conn.execute(
        "INSERT INTO area (label, description, seeded, is_unsorted) "
        "VALUES (?, ?, 0, 0)",
        (label, description),
    )
    conn.commit()
    if cursor.lastrowid is None:
        raise RuntimeError("INSERT into area did not produce a row id")
    return cursor.lastrowid


def rename_area(conn: sqlite3.Connection, area_id: int, new_label: str) -> None:
    """Rename a live Area in place. Stable ids carry the reference;
    labels are display-only (LVTM-0003), so this touches one row and
    breaks no view."""
    new_label = new_label.strip()
    if not new_label:
        raise ValueError("Area label must not be empty")
    validate_area_id(conn, area_id)
    conn.execute("UPDATE area SET label = ? WHERE id = ?", (new_label, area_id))
    conn.commit()


def retire_area(
    conn: sqlite3.Connection,
    area_id: int,
    reassign_to_id: int,
    tables: list[tuple[str, str]] | None = None,
) -> None:
    """Retire an Area, re-pointing every area-bearing row to
    `reassign_to_id` first, in one transaction, so nothing is ever
    orphaned (LVTM-0003).

    This is also what merging two Areas is: merge A into B by calling
    `retire_area(conn, A, reassign_to_id=B)`. Both operations are
    mechanically identical — move A's rows to B, then soft-delete A —
    so `merge_areas` is an alias, not a second implementation.
    """
    if tables is None:
        tables = _discover_area_bearing_tables(conn)

    row = get_area(conn, area_id)
    if row is None:
        raise ValueError(f"Area id={area_id} does not exist")
    if row["deleted_at"] is not None:
        raise ValueError(f"Area id={area_id} is already retired")
    if row["is_unsorted"]:
        raise ValueError("Unsorted cannot be retired")
    if area_id == reassign_to_id:
        raise ValueError("cannot reassign an Area's rows onto itself")

    validate_area_id(conn, reassign_to_id)  # must be real, live, non-Unsorted

    for table, column in tables:
        if not (_IDENTIFIER_RE.match(table) and _IDENTIFIER_RE.match(column)):
            raise ValueError(f"unsafe table/column identifier: {table}.{column}")

    with conn:
        for table, column in tables:
            conn.execute(
                f"UPDATE {table} SET {column} = ? WHERE {column} = ?",
                (reassign_to_id, area_id),
            )
        conn.execute(
            "UPDATE area SET deleted_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') "
            "WHERE id = ?",
            (area_id,),
        )


# Merging two Areas is the same primitive as retiring one into another —
# see `retire_area`'s docstring.
merge_areas = retire_area
