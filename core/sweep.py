"""Sweep -- the bulk re-tag operation (ticket 18 D2; 05 D7; LVTM-0003 D5).

"A new Area does not retroactively claim the rows that should have been
it" (02 D5), so Sweep proposes moving every already-classified Item,
Habit, Allowance or Goal (LVTM-0003 D7: all four carry exactly one Area)
that looks like it belongs in a freshly-relevant Area, grouped by where
it currently sits, and lets the human tick the individual rows
they actually want moved before anything moves. It is "the only operation in this app that
overwrites correctly-classified data on a machine's suggestion" (05 D7),
so every design choice below leans toward reversibility over cleverness.

⚠️ **Candidate matching is a plain case-insensitive substring match**
against the destination Area's own `label` -- not a re-run of the
Telegram capture classifier. CLAUDE.md is explicit that the LLM has
exactly two call sites (per-message classification, one coaching note a
month); a bulk preview firing one LLM call per live entity on every
`/sweep/preview` request would add an unbounded, non-deterministic third
site, and would make this endpoint slow and untestable without a network
mock. A label substring against the same `label`/`description` pair the
classifier prompt is itself built from (LVTM-0003) is a deliberately
modest stand-in: cheap, deterministic, fully offline, and directionally
the same signal. It will under-propose (an item that says "novel"
won't match an Area labelled "Reading") -- accepted, because every
excluded/uncaught row can still be re-tagged by hand, and Sweep's own
per-ITEM review already assumes the machine's proposal needs human
judgement, not that it is complete.

⚠️ **Selection is per item, never per group.** Substring matching is
demonstrably noisy -- sweeping into an Area labelled `Work` matches
"Finish homework", "Workout at the gym", "Talk to coworker" and "Pay off
my network bill", none of which belong there. Accepting a whole group in
one tap would turn that noise into silent data loss on the one operation
this module's own header calls the riskiest in the app, so `apply_sweep`
takes the ids the human actually ticked.

⚠️ **What the `xp` figure means: windowed growth, never a lifetime
total.** LVTM-0026 removed the Ledger, so `core.economy.area.area_share`
re-attributes an entity's earned history to whichever Area its `area_id`
currently points at. An earlier draft therefore showed each item's
*all-time* growth here, arguing a one-shot preview sat outside
LVTM-0012's reach. It does not: that ADR says *"Never render an unbounded
lifetime XP total, not even in a debug view that ships"*, which
pre-emptively refuses exactly that argument, and `SweepPreview.tsx` is a
shipped, user-facing screen. Every `xp` below is therefore realized growth
over `SWEEP_WINDOW_DAYS`, and the result carries the `since` date the UI
must display alongside it. This does understate the true blast radius of
re-filing a years-old entity -- an accepted, deliberate cost of obeying
the rule rather than carving a private exception into it.

⚠️ **The batch is persisted at preview time, not merely computed.**
`/sweep/apply` must move exactly what `/sweep/preview` showed (never a
freshly re-derived candidate set that could have quietly changed), and
`/sweep/undo` must reverse exactly what `/sweep/apply` actually moved,
including when some groups were excluded. Both requirements need the
proposal sitting in a table (`sweep_batch`/`sweep_batch_item`,
migration `0018_sweep.sql`) before either later call runs -- an
in-memory-only "preview token" cannot survive a process restart between
calls and cannot be the source of truth `undo` reverses against.

⚠️ **Staleness**: `apply`/`undo` both re-check the entity's *current*
`area_id` against the value snapshotted at preview time before touching
anything. A row whose Area has drifted since preview (re-filed by hand,
merged, soft-deleted) is silently skipped rather than force-moved -- the
human approved what the preview showed them, never whatever the database
happens to look like by the time they click Apply.

⚠️ **Idempotency** falls out of the same two timestamp columns, not a
separate flag: `apply` only ever considers rows with `moved_at IS NULL`,
so a second `/sweep/apply` call on an already-applied batch finds nothing
left to move (its excluded rows are still excluded, its moved rows are
already moved) and returns `moved=0`. `undo` mirrors this with
`undone_at`, so a second `/sweep/undo` call is likewise a safe no-op.
"""
from __future__ import annotations

import sqlite3
from fractions import Fraction
from dataclasses import dataclass
from datetime import date, timedelta

from core.areas import get_area, validate_area_id
from core.economy.allowance_units import fold_allowance_economy
from core.economy.goal_task_units import fold_goal_economy, fold_task_economy
from core.economy.habit_units import fold_habit_economy
from core.economy.price import round_xp

# (table, live view, display-name column) for every area-bearing entity
# kind (LVTM-0003 D7). A fixed, hand-maintained tuple rather than
# `core.areas._discover_area_bearing_tables`'s schema-driven discovery:
# that helper only needs a column name to blind-copy (`retire_area`'s
# UPDATE), but a Sweep candidate also needs to know *how to display it*
# (which column is the human-readable name) and *how to price it* (which
# per-entity economy fold applies) -- both are kind-specific judgment
# calls a generic discovery pass cannot make on its own.
_AREA_BEARING_ENTITIES: tuple[tuple[str, str, str], ...] = (
    ("item", "item_live", "body"),
    ("habit", "habit_live", "name"),
    ("allowance", "allowance_live", "name"),
    ("goal", "goal_live", "name"),
)

_LIVE_VIEW_BY_TABLE: dict[str, str] = {table: view for table, view, _ in _AREA_BEARING_ENTITIES}


SWEEP_WINDOW_DAYS = 30
"""How far back a preview's XP figures look.

⚠️ Sweep does NOT show a lifetime total. An earlier draft did, arguing a
one-shot preview was outside LVTM-0012's reach. It is not:
`docs/adr/0012-xp-is-windowed-growth-from-a-baseline.md` says *"Never
render an unbounded lifetime XP total, not even in a debug view that
ships. It is the one artifact this ADR exists to prevent"* -- it
pre-emptively refuses exactly that "but this surface is different"
argument, and `SweepPreview.tsx` is a shipped, user-facing screen. So the
figure is windowed and carries its `since` date, the identical shape
every other XP figure in this app already uses. 30 days matches
`Growth`'s own default window, so the two screens are read on the same
scale rather than inviting a silent comparison between a 30-day number
and an all-time one."""


def window_since(today: date) -> date:
    """The preview window's start -- returned to the caller so the UI can
    label the figure with its `since` date, which LVTM-0012 requires of
    every XP number it permits."""
    return today - timedelta(days=SWEEP_WINDOW_DAYS)


def _in_window(events: object, since: date, until: date) -> int:
    """Sum the `xp` of priced events falling inside `[since, until]`.

    Events carry an `on` date (`core.economy.fold.PricedEvent`); a Goal's
    events are the one exception with no per-event date to filter on, and
    are handled by their own branch below.

    ⚠️ **Rounds at this boundary, deliberately.** Since ticket 59,
    `PricedEvent.xp` is an exact `Fraction` (LVTM-0030 -- Consistency is
    `(101/100)^s`, which only stays exact as a rational). Sweep is outside
    the economy package: it writes this figure straight into
    `sweep_batch_item.xp`, an INTEGER column, and `sqlite3` refuses to bind
    a `Fraction` at all -- `ProgrammingError: type 'Fraction' is not
    supported`, which is how this was found. `round_xp` is the one rounding
    boundary (`core.economy.price`), so the sum is kept exact across the
    whole window and rounded exactly once, here, rather than per event."""
    return round_xp(sum((e.xp for e in events if since <= e.on <= until), Fraction(0)))  # type: ignore[attr-defined]


def _entity_xp(conn: sqlite3.Connection, entity_table: str, entity_id: int, today: date) -> int:
    """This one entity's realized growth (`Σ earned − Σ breaks`) over the
    last `SWEEP_WINDOW_DAYS`, never all time -- see `SWEEP_WINDOW_DAYS`
    for why. Every branch calls the same per-entity fold
    `core.economy.fold._fold_everything` itself calls, so this can never
    disagree with what `growth`/`core.economy.area.area_share` would
    compute for the same entity over the same window."""
    since = window_since(today)
    if entity_table == "item":
        fold = fold_task_economy(conn, entity_id, today)
        return _in_window(fold.earned, since, today)
    if entity_table == "habit":
        # Mirrors `core.economy.fold._fold_everything`'s own horizon --
        # one day past `today`, so a still-open final period is not
        # treated as already closed.
        fold = fold_habit_economy(conn, entity_id, today + timedelta(days=1))
        return _in_window(fold.earned, since, today) - _in_window(fold.breaks, since, today)
    if entity_table == "allowance":
        fold = fold_allowance_economy(conn, entity_id, today + timedelta(days=1))
        return _in_window(fold.earned, since, today) - _in_window(fold.breaks, since, today)
    if entity_table == "goal":
        # A Goal's earned event is priced at its achievement, which
        # `fold_goal_economy` dates like any other -- filtered the same way.
        fold = fold_goal_economy(conn, entity_id)
        return _in_window(fold.earned, since, today)
    raise ValueError(f"unknown area-bearing table {entity_table!r}")  # pragma: no cover


@dataclass(frozen=True)
class SweepItem:
    id: int
    name: str
    xp: int


@dataclass(frozen=True)
class SweepGroup:
    from_area_id: int
    from_area_name: str
    to_area_id: int
    to_area_name: str
    count: int
    xp: int
    items: tuple[SweepItem, ...]


@dataclass(frozen=True)
class SweepPreviewResult:
    batch_id: int
    total_items: int
    total_xp: int
    groups: tuple[SweepGroup, ...]
    # ⚠️ Every XP figure in this result is windowed from this date, and the
    # UI must show it. LVTM-0012 permits an XP number only when it carries
    # the baseline it grew from -- see `SWEEP_WINDOW_DAYS`.
    since: date


def _load_preview(
    conn: sqlite3.Connection, batch_id: int, today: date
) -> SweepPreviewResult:
    """Re-reads a batch's persisted rows back into the response shape.
    Area labels (both source and destination) are read live, never
    frozen -- a rename between preview and apply should show the new
    label, matching LVTM-0002/LVTM-0003's "labels are display-only, ids
    carry the reference"."""
    batch = conn.execute("SELECT * FROM sweep_batch WHERE id = ?", (batch_id,)).fetchone()
    if batch is None:
        raise ValueError(f"sweep batch id={batch_id} does not exist")
    to_area = get_area(conn, batch["to_area_id"])
    to_area_name = to_area["label"] if to_area is not None else "(retired Area)"

    rows = conn.execute(
        "SELECT * FROM sweep_batch_item WHERE batch_id = ? ORDER BY from_area_id, id",
        (batch_id,),
    ).fetchall()

    rows_by_source: dict[int, list[sqlite3.Row]] = {}
    for row in rows:
        rows_by_source.setdefault(row["from_area_id"], []).append(row)

    groups: list[SweepGroup] = []
    total_items = 0
    total_xp = 0
    for from_area_id in sorted(rows_by_source):
        source_rows = rows_by_source[from_area_id]
        from_area = get_area(conn, from_area_id)
        from_area_name = from_area["label"] if from_area is not None else "(retired Area)"
        group_xp = sum(r["xp"] for r in source_rows)
        groups.append(
            SweepGroup(
                from_area_id=from_area_id,
                from_area_name=from_area_name,
                to_area_id=batch["to_area_id"],
                to_area_name=to_area_name,
                count=len(source_rows),
                xp=group_xp,
                items=tuple(
                    SweepItem(id=r["id"], name=r["name"], xp=r["xp"]) for r in source_rows
                ),
            )
        )
        total_items += len(source_rows)
        total_xp += group_xp

    return SweepPreviewResult(
        batch_id=batch_id,
        total_items=total_items,
        total_xp=total_xp,
        groups=tuple(groups),
        since=window_since(today),
    )


def preview_sweep(conn: sqlite3.Connection, to_area_id: int, today: date) -> SweepPreviewResult:
    """Proposes a Sweep into `to_area_id` and persists it as a new batch.

    `to_area_id` is validated through `core.areas.validate_area_id` --
    the same choke point every other hand-facing Area write goes through
    -- so Unsorted, a retired id, or an unknown id are all rejected
    before anything is written (CLAUDE.md: "never give Unsorted a
    route"; a Sweep destination is exactly the hand-facing case that
    rule targets).
    """
    validate_area_id(conn, to_area_id)
    to_area = get_area(conn, to_area_id)
    assert to_area is not None  # validate_area_id already proved this
    needle = to_area["label"].strip().lower()

    candidates: list[tuple[str, int, int, str]] = []  # (table, entity_id, from_area_id, name)
    for table, live_view, name_column in _AREA_BEARING_ENTITIES:
        rows = conn.execute(
            f"SELECT id, area_id, {name_column} AS display_name FROM {live_view} "
            "WHERE area_id != ?",
            (to_area_id,),
        ).fetchall()
        for row in rows:
            display_name = row["display_name"]
            if needle and needle in display_name.strip().lower():
                candidates.append((table, row["id"], row["area_id"], display_name))

    cursor = conn.execute("INSERT INTO sweep_batch (to_area_id) VALUES (?)", (to_area_id,))
    batch_id = cursor.lastrowid
    if batch_id is None:
        raise RuntimeError("INSERT into sweep_batch did not produce a row id")

    for table, entity_id, from_area_id, display_name in candidates:
        xp = _entity_xp(conn, table, entity_id, today)
        conn.execute(
            "INSERT INTO sweep_batch_item "
            "(batch_id, entity_table, entity_id, from_area_id, name, xp) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (batch_id, table, entity_id, from_area_id, display_name, xp),
        )
    conn.commit()

    return _load_preview(conn, batch_id, today)


# `apply_sweep`/`undo_sweep` (the write side) live in `core/sweep_apply.py`
# -- split out purely to keep both files under this project's ~300-line
# convention. That module imports `_LIVE_VIEW_BY_TABLE` from here rather
# than redefining it, mirroring this codebase's established cross-module
# private-helper convention (see `core/economy/fold.py`'s docstring for
# the precedent -- `core.economy.area` reaching into `core.economy.fold
# ._fold_everything` the same way).
