"""`apply_sweep`/`undo_sweep` -- the write side of Sweep (ticket 18 D2;
05 D7). Split out of `core/sweep.py` purely to keep both files under this
project's ~300-line file-size convention; see that module's own docstring
for the full design rationale (candidate matching, what `xp` means,
persisted-batch model, staleness, idempotency) that both files share.
"""
from __future__ import annotations

import sqlite3

from core.sweep import _LIVE_VIEW_BY_TABLE


def apply_sweep(
    conn: sqlite3.Connection, batch_id: int, selected_item_ids: list[int]
) -> dict[str, int]:
    """Moves exactly the ticked, non-stale rows of `batch_id` to the
    batch's `to_area_id`, in one transaction -- mirroring
    `core.areas.retire_area`'s "re-point every row first, in one
    transaction, so nothing is ever orphaned" model, applied to a
    proposed set of rows instead of a whole Area's worth.

    ⚠️ **Opt-IN, per item.** `selected_item_ids` are `sweep_batch_item`
    ids the human actually ticked; anything absent is left untouched.
    This replaced a per-GROUP exclusion list, where the default was to
    move a whole source Area's worth unless the user opted it out.
    Candidate matching is a substring of the destination Area's label
    (`core.sweep`), which is demonstrably noisy -- sweeping into `Work`
    proposes "Finish homework", "Workout at the gym", "Talk to coworker"
    and "Pay off my network bill" -- so a group-level accept turned that
    noise into silent, bulk mis-filing of correctly-classified data on
    one tap. Opting in cannot: an unticked row simply never moves.

    An empty `selected_item_ids` is therefore a legitimate no-op
    (`moved=0`), not an error: "I reviewed the proposal and want none of
    it" is a real answer."""
    batch = conn.execute("SELECT * FROM sweep_batch WHERE id = ?", (batch_id,)).fetchone()
    if batch is None:
        raise ValueError(f"sweep batch id={batch_id} does not exist")

    selected = set(selected_item_ids)
    to_area_id = batch["to_area_id"]

    pending = conn.execute(
        "SELECT * FROM sweep_batch_item WHERE batch_id = ? "
        "AND moved_at IS NULL AND undone_at IS NULL",
        (batch_id,),
    ).fetchall()

    moved = 0
    moved_xp = 0

    with conn:
        for item in pending:
            if item["id"] not in selected:
                continue  # never ticked -- opt-in, so it stays where it is

            entity_table = item["entity_table"]
            if entity_table not in _LIVE_VIEW_BY_TABLE:  # pragma: no cover - defensive
                raise ValueError(f"unknown area-bearing table {entity_table!r}")
            live_view = _LIVE_VIEW_BY_TABLE[entity_table]

            current = conn.execute(
                f"SELECT area_id FROM {live_view} WHERE id = ?", (item["entity_id"],)
            ).fetchone()
            # Staleness: only move a row whose current Area still matches
            # exactly what the preview showed. `current is None` covers
            # both "no longer live" (soft-deleted since preview) and,
            # defensively, a since-vanished id.
            if current is None or current["area_id"] != item["from_area_id"]:
                continue

            conn.execute(
                f"UPDATE {entity_table} SET area_id = ? WHERE id = ?",
                (to_area_id, item["entity_id"]),
            )
            conn.execute(
                "UPDATE sweep_batch_item SET moved_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') "
                "WHERE id = ?",
                (item["id"],),
            )
            moved += 1
            moved_xp += item["xp"]

        if batch["applied_at"] is None:
            conn.execute(
                "UPDATE sweep_batch SET applied_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') "
                "WHERE id = ?",
                (batch_id,),
            )

    return {"moved": moved, "xp": moved_xp}


def undo_sweep(conn: sqlite3.Connection, batch_id: int) -> None:
    """Reverses every row `apply_sweep` actually moved, as one batch --
    05 D7's "undo as a unit" -- putting each one back in the Area it
    actually came from (`from_area_id`), never merely "some shared
    Area". Safe to call on a batch that was never applied (there is
    nothing with `moved_at IS NOT NULL` to reverse) and safe to call
    twice (the second call finds nothing left with `undone_at IS NULL`)."""
    batch = conn.execute("SELECT * FROM sweep_batch WHERE id = ?", (batch_id,)).fetchone()
    if batch is None:
        raise ValueError(f"sweep batch id={batch_id} does not exist")

    to_area_id = batch["to_area_id"]
    moved = conn.execute(
        "SELECT * FROM sweep_batch_item WHERE batch_id = ? "
        "AND moved_at IS NOT NULL AND undone_at IS NULL",
        (batch_id,),
    ).fetchall()

    with conn:
        for item in moved:
            entity_table = item["entity_table"]
            if entity_table not in _LIVE_VIEW_BY_TABLE:  # pragma: no cover - defensive
                raise ValueError(f"unknown area-bearing table {entity_table!r}")
            live_view = _LIVE_VIEW_BY_TABLE[entity_table]

            current = conn.execute(
                f"SELECT area_id FROM {live_view} WHERE id = ?", (item["entity_id"],)
            ).fetchone()
            # Staleness, symmetric with apply: only reverse a row that is
            # still sitting where the sweep put it. If something else
            # re-filed it away from `to_area_id` since apply, leave it be
            # rather than yanking it back onto a source Area the human no
            # longer associates it with.
            if current is None or current["area_id"] != to_area_id:
                continue

            conn.execute(
                f"UPDATE {entity_table} SET area_id = ? WHERE id = ?",
                (item["from_area_id"], item["entity_id"]),
            )
            conn.execute(
                "UPDATE sweep_batch_item SET undone_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') "
                "WHERE id = ?",
                (item["id"],),
            )

        if batch["undone_at"] is None:
            conn.execute(
                "UPDATE sweep_batch SET undone_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') "
                "WHERE id = ?",
                (batch_id,),
            )
