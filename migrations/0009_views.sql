-- 0009_views.sql
--
-- Creates the `view` table and its `view_area` join table (ticket 27;
-- LVTM-0010): a view stores a scope and nothing else -- no widget list,
-- no widget order, no widget ids, ever.
--
-- A `view` row exists ONLY for a user's deliberately named/saved view (a
-- bookmark). An ad-hoc, never-saved scope reaching a widget endpoint
-- directly via query parameters needs no row here at all -- see
-- core/views.py's `build_scope`.
--
-- Scope = the one axis a view pins: a specific set of Areas, or "all of
-- them" -- represented explicitly via `all_areas`, never as an empty
-- `view_area` result set (an empty set of pinned Areas would conflate
-- "asking about nothing" with "asking about everything"). Exactly one of
-- "all_areas = 1 and zero view_area rows" or "all_areas = 0 and one or
-- more view_area rows" holds for any live view -- enforced in
-- core/views.py, not by a CHECK here, since a CHECK cannot see a sibling
-- table's row count.
--
-- No BEGIN/COMMIT here: the migration runner (core/db.py) wraps this
-- file's statements together with its own schema_version bookkeeping in
-- one atomic transaction, so applying a migration and recording it can
-- never be split by a crash.

CREATE TABLE view (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    all_areas  INTEGER NOT NULL CHECK (all_areas IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    deleted_at TEXT
);

-- Reads go through this view; writes go to the table (LVTM-0002).
CREATE VIEW view_live AS
    SELECT * FROM view WHERE deleted_at IS NULL;

-- Many-to-many: a saved view scoped to several Areas at once (user story
-- 6, "a view spans several Areas"). Populated only when the owning
-- view's `all_areas = 0`. The column is literally named `area_id` so
-- `core.areas._discover_area_bearing_tables` finds this table for free
-- when an Area is retired or merged -- no change to core/areas.py
-- needed.
CREATE TABLE view_area (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    view_id INTEGER NOT NULL REFERENCES view(id),
    area_id INTEGER NOT NULL REFERENCES area(id)
);

CREATE INDEX ix_view_area_view_id ON view_area (view_id);
CREATE INDEX ix_view_area_area_id ON view_area (area_id);

-- ⚠️ Deliberately NO unique index on (view_id, area_id). `core.views`'s
-- own write paths never create a duplicate row by construction (an
-- incoming area_id list is de-duplicated before insert), but
-- `core.areas.retire_area`'s generic re-pointing mechanism runs a blind
-- `UPDATE view_area SET area_id = ? WHERE area_id = ?` against every
-- area-bearing table it discovers, with no idea that `view_area` has a
-- meaningful compound key. If a view is already scoped to BOTH the Area
-- being retired and the Area it is being reassigned to, that blind
-- UPDATE would either violate a unique constraint (aborting the whole
-- retire transaction -- a crash) or, with no constraint at all, leave
-- behind a genuine duplicate row.
--
-- This trigger is the third option the ticket names: de-duplicate AFTER
-- the generic re-point runs, in the same transaction, with no constraint
-- in the way to abort it first. It fires once per row the blind UPDATE
-- touches and deletes any *other* row left pointing at the same
-- (view_id, area_id) pair -- i.e. the row that already existed for the
-- reassignment target before the retire began. Self-healing, not
-- preventive: it cannot run before the row exists, only clean up right
-- after.
CREATE TRIGGER trg_view_area_dedupe_after_repoint
AFTER UPDATE OF area_id ON view_area
FOR EACH ROW
BEGIN
    DELETE FROM view_area
    WHERE view_id = NEW.view_id
      AND area_id = NEW.area_id
      AND id != NEW.id;
END;
