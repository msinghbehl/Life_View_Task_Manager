-- 0018_sweep.sql
--
-- Creates the Sweep batch tables (ticket 18 D2; 05 D7; LVTM-0003 D5).
-- Sweep is the bulk re-tag operation that re-attributes existing Items,
-- Habits, Allowances and Goals to a different, freshly-relevant Area --
-- "the only operation in this app that overwrites correctly-classified
-- data on a machine's suggestion" (05 D7). See `core/sweep.py` for the
-- full read/write side and every design decision this table shape
-- exists to support.
--
-- A batch is **persisted at preview time**, not merely computed and
-- handed back as an opaque token: `/sweep/apply` must be able to move
-- exactly what `/sweep/preview` showed (never a re-derived, possibly
-- different, candidate set), and `/sweep/undo` must be able to reverse
-- exactly what `/sweep/apply` actually moved, including when the human
-- excluded some groups. Both require the proposal to already be sitting
-- in a table by the time either later call runs.
--
-- No BEGIN/COMMIT here: the migration runner (core/db.py) wraps this
-- file's statements together with its own schema_version bookkeeping in
-- one atomic transaction, so applying a migration and recording it can
-- never be split by a crash.

CREATE TABLE sweep_batch (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    to_area_id  INTEGER NOT NULL REFERENCES area(id),

    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),

    -- Set once, the first time `/sweep/apply` actually runs against this
    -- batch -- never advanced again on a later, idempotent re-apply.
    applied_at  TEXT,

    -- Set once, the first time `/sweep/undo` actually runs against this
    -- batch -- never advanced again on a later, idempotent re-undo.
    undone_at   TEXT
);

-- Never hard-deleted or overwritten (LVTM-0002's soft-delete promise,
-- extended to a batch record instead of a single entity): a Sweep batch
-- is itself a small piece of history once applied, and undo re-points
-- rows rather than erasing the record that they ever moved.
CREATE TABLE sweep_batch_item (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id      INTEGER NOT NULL REFERENCES sweep_batch(id),

    -- Which area-bearing table this candidate lives on (LVTM-0003 D7:
    -- every Item, Habit, Allowance and Goal carries exactly one Area).
    entity_table  TEXT NOT NULL CHECK (entity_table IN ('item', 'habit', 'allowance', 'goal')),
    entity_id     INTEGER NOT NULL,

    -- Snapshotted at preview time -- the Area this row actually sat in
    -- when it was proposed. This is both the group key the preview
    -- response is built from AND the staleness anchor `apply`/`undo`
    -- re-check against: if the entity's *current* area_id has since
    -- drifted away from this value (something else re-filed it, or it
    -- was soft-deleted, between preview and apply), that row is skipped
    -- rather than force-moved -- never move something the human did not
    -- actually see in the preview they approved.
    from_area_id  INTEGER NOT NULL REFERENCES area(id),

    -- Snapshotted display name and XP at preview time (see
    -- `core/sweep.py` for what the XP figure means). Frozen rather than
    -- re-derived at apply time, matching `apply`'s own staleness rule:
    -- what the human reviewed is what they are committing to, not a
    -- number that could have quietly moved on since.
    name          TEXT NOT NULL,
    xp            INTEGER NOT NULL,

    -- Set when this specific row was actually moved by `/sweep/apply`
    -- (NULL if it was excluded, or skipped for staleness). Checking this
    -- column (rather than re-deriving "was it moved") is what makes a
    -- second `/sweep/apply` call on the same batch a no-op instead of a
    -- double move.
    moved_at      TEXT,

    -- Set when this specific row was actually reversed by
    -- `/sweep/undo`. Symmetric with `moved_at` -- a second `/sweep/undo`
    -- call finds nothing left with `moved_at IS NOT NULL AND undone_at
    -- IS NULL` and safely does nothing.
    undone_at     TEXT
);

CREATE INDEX ix_sweep_batch_item_batch_id ON sweep_batch_item (batch_id);
