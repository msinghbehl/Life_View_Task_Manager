-- 0001_area.sql
--
-- Creates the Area table (LVTM-0003) and its `_live` read view
-- (LVTM-0002), then seeds the six default Areas plus the one
-- machine-reachable-only Unsorted row.
--
-- Version side-table convention (LVTM-0024), documented here since no
-- entity in this phase needs one yet: a Version is one dated row of a
-- commitment's configuration, living on its own typed table, never as a
-- column on the entity row it configures. Shape, for phases 2-5 to copy:
--
--   CREATE TABLE <entity>_<field_group> (
--       id             INTEGER PRIMARY KEY AUTOINCREMENT,
--       <entity>_id    INTEGER NOT NULL REFERENCES <entity>(id),
--       <config columns...>,
--       effective_from TEXT NOT NULL   -- ISO date; read as-of-the-date
--   );
--
-- A field belongs on a table like this, not on the entity row, iff
-- `mark(day) = satisfied / required` reads it (LVTM-0024). Look it up
-- as-of-the-date, never as-of-now.
--
-- No BEGIN/COMMIT here: the migration runner (core/db.py) wraps this
-- file's statements together with its own schema_version bookkeeping in
-- one atomic transaction, so applying a migration and recording it can
-- never be split by a crash.

CREATE TABLE area (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    label        TEXT NOT NULL,
    description  TEXT NOT NULL,
    seeded       INTEGER NOT NULL DEFAULT 0 CHECK (seeded IN (0, 1)),
    -- `is_unsorted` is not part of LVTM-0003's sketch of the four
    -- cosmetic fields (id, label, description, seeded); it is added
    -- here because Unsorted must stay identifiable even if its label is
    -- ever edited, which is what actually lets `validate_area_id` keep
    -- it structurally unreachable by hand rather than by convention.
    is_unsorted  INTEGER NOT NULL DEFAULT 0 CHECK (is_unsorted IN (0, 1)),
    created_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    deleted_at   TEXT
);

-- At most one row may ever be the Unsorted state.
CREATE UNIQUE INDEX ux_area_unsorted_singleton
    ON area (is_unsorted)
    WHERE is_unsorted = 1;

-- Reads go through this view; writes go to the table (LVTM-0002).
CREATE VIEW area_live AS
    SELECT * FROM area WHERE deleted_at IS NULL;

INSERT INTO area (label, description, seeded, is_unsorted) VALUES
    ('Fitness',
     'Training, movement, nutrition and physical health.',
     1, 0),
    ('Financial',
     'Spending, saving, budgeting and net worth.',
     1, 0),
    ('Work',
     'Current-job obligations — externally set, always loud.',
     1, 0),
    ('Career',
     'Self-directed trajectory: learning, side projects, networking, applications.',
     1, 0),
    ('Personal',
     'Relationships, health admin, home and errands.',
     1, 0),
    ('Leisure',
     'Rest, hobbies and anything done purely for its own sake.',
     1, 0),
    ('Unsorted',
     'Machine-reachable only — where the classifier files something it genuinely cannot place. Never offered in any picker.',
     1, 1);
