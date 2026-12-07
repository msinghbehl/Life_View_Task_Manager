-- 0046_change_set.sql
--
-- A Change set (ticket 166; CONTEXT.md "Change set"; LVTM-0042): a pending
-- list of configuration lines an agent proposed, written to the real tables
-- only when approved. `core/change_sets/` owns every read and write.
--
-- "One pending at a time" is a database fact, not a Python habit: the
-- partial unique index below refuses a second pending row whoever inserts it.
--
-- `change_set_line.kind` has no CHECK on purpose: kinds grow slice by slice
-- (165's slices 4-9), and `core.change_sets.lines.LineKind` is the boundary
-- that refuses an off-list kind. `reason_source` already admits
-- `standing_fact` so slice 4 needs no table rebuild.
--
-- ⚠️ `shown_impact` is what the person was shown, kept as a record like a
-- Receipt's text, never a derived figure read back as truth (LVTM-0006). It
-- exists only so approval can tell whether the impact moved.
--
-- The migration runner (core/db.py) wraps this file in one atomic
-- transaction with schema_version bookkeeping.
CREATE TABLE change_set (
    id         INTEGER PRIMARY KEY,
    summary    TEXT NOT NULL,
    status     TEXT NOT NULL
               CHECK (status IN ('pending', 'superseded', 'applied', 'partial', 'discarded')),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    decided_at TEXT
);

CREATE UNIQUE INDEX ux_change_set_one_pending ON change_set (status) WHERE status = 'pending';

CREATE TABLE change_set_line (
    id                INTEGER PRIMARY KEY,
    change_set_id     INTEGER NOT NULL REFERENCES change_set (id),
    position          INTEGER NOT NULL CHECK (position >= 1),
    kind              TEXT NOT NULL,
    payload_json      TEXT NOT NULL,
    reason            TEXT NOT NULL,
    reason_source     TEXT NOT NULL CHECK (reason_source IN ('log', 'chat', 'standing_fact')),
    deselected        INTEGER NOT NULL DEFAULT 0 CHECK (deselected IN (0, 1)),
    shown_impact      TEXT NOT NULL,
    applied_entity_id INTEGER,
    applied_at        TEXT,
    UNIQUE (change_set_id, position)
);
