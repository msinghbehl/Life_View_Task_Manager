-- 0043_logged_set_four_efforts.sql
--
-- Ticket 151: a set's effort gains a fourth answer, "0-1 left".
--
-- The codes become the upper end of each bucket, hardest first, so the
-- hardest set is still the `min` (progression_reads.logged_reps_and_rir):
-- 0 = failed, 1 = 0-1 left, 2 = 1-2 left, 3 = 3+ left. Before this file, 1
-- meant 1-2 left, so every existing `rir = 1` row is rewritten to 2.
--
-- `session_rir` (0030) is NOT rebuilt. Its 1 still means 1-2 left, and
-- `logged_reps_and_rir` maps it to 2 on read.
--
-- ⚠️ SQLite cannot alter a CHECK in place, so `logged_set` is rebuilt the way
-- 0019 rebuilt `allowance`/`entry`/`goal`: stash the rows in a TEMP table,
-- drop, recreate, put them back by id. No other table references
-- `logged_set`, so nothing has to be emptied first, and the one foreign key
-- that points at it is its own `replaces_id`. Dropping the table also drops
-- its `sqlite_sequence` row, so the stashed `seq` is restored rather than
-- left to `max(id)`: ids are never reused (AUTOINCREMENT).
--
-- ⚠️ The columns below are 0030's DDL plus 0041's `rir`/`replaces_id` and
-- 0042's `logged_at`, in that order, with only the `rir` CHECK widened.

CREATE TEMP TABLE _stash_logged_set AS SELECT * FROM logged_set;
CREATE TEMP TABLE _stash_logged_set_seq AS
    SELECT seq FROM sqlite_sequence WHERE name = 'logged_set';

DROP VIEW logged_set_live;
DROP TABLE logged_set;

CREATE TABLE logged_set (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id          INTEGER NOT NULL REFERENCES session(id),
    prescribed_set_id   INTEGER NOT NULL REFERENCES prescribed_set(id),
    set_no              INTEGER NOT NULL CHECK (set_no > 0),
    reps                INTEGER NOT NULL CHECK (reps >= 0),

    -- Scaled integer (LVTM-0007).
    load                INTEGER NOT NULL CHECK (load >= 0),

    source              TEXT NOT NULL CHECK (source IN ('bot', 'web', 'script')),

    -- Voidable, never hard-deleted (LVTM-0002).
    voided_at           TEXT,

    -- 0 failed, 1 = 0-1 left, 2 = 1-2 left, 3 = 3+ left, NULL when nobody said.
    rir                 INTEGER CHECK (rir IN (0, 1, 2, 3)),

    -- The voided row this Correction replaces (0041).
    replaces_id         INTEGER REFERENCES logged_set(id),

    -- UTC write instant (0042), NULL for rows written before it.
    logged_at           TEXT
);

INSERT INTO logged_set (id, session_id, prescribed_set_id, set_no, reps, load, source,
                        voided_at, rir, replaces_id, logged_at)
SELECT id, session_id, prescribed_set_id, set_no, reps, load, source,
       voided_at, CASE rir WHEN 1 THEN 2 ELSE rir END, replaces_id, logged_at
FROM _stash_logged_set
ORDER BY id;

DELETE FROM sqlite_sequence WHERE name = 'logged_set';
INSERT INTO sqlite_sequence (name, seq) SELECT 'logged_set', seq FROM _stash_logged_set_seq;

CREATE INDEX ix_logged_set_session_id ON logged_set (session_id);
CREATE INDEX ix_logged_set_prescribed_set_id ON logged_set (prescribed_set_id);
CREATE UNIQUE INDEX ux_logged_set_prescribed_set_no
    ON logged_set (prescribed_set_id, set_no)
    WHERE voided_at IS NULL;

CREATE VIEW logged_set_live AS
    SELECT * FROM logged_set WHERE voided_at IS NULL;

DROP TABLE _stash_logged_set;
DROP TABLE _stash_logged_set_seq;
