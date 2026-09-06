-- 0019_fluid_ounces_unit.sql
--
-- Adds FLUID_OUNCES to the `unit` CHECK constraint on `allowance`,
-- `entry` and `goal`.
--
-- ⚠️ **Why the constraint has to move at all.** `core.units.Unit` is a
-- genuine code enum (LVTM-0003) and adding a member is a deliberate code
-- change -- but the enum and this CHECK are two halves of one rule, and a
-- half-applied change is worse than neither. With the enum widened and the
-- CHECK not, `Unit.FLUID_OUNCES` type-checks, passes every Python
-- validation path, reaches the INSERT, and dies on an IntegrityError at
-- runtime -- from the web form, from the bot, from anywhere. This file is
-- the other half. Real fluid-intake tracking (a >=100 oz/day Floor) is the
-- use that forced it; whole ounces, so `_DECIMAL_PLACES` gives it 0.
--
-- ⚠️ **Why the children are emptied and refilled rather than left alone.**
-- SQLite cannot alter a CHECK in place, so each table must be rebuilt, and
-- rebuilding a *parent* fights foreign keys. Three approaches were tried
-- against real data and all three failed:
--   * `PRAGMA foreign_keys=OFF` -- a documented NO-OP inside a transaction,
--     and core/db.py wraps every migration in BEGIN/COMMIT. Reads as
--     protection while doing nothing whatsoever.
--   * `PRAGMA defer_foreign_keys=ON` -- does apply inside a transaction,
--     but only postpones the check to COMMIT, and SQLite does not
--     reconcile the deferred violation once the parent has been replaced
--     by a different table object.
--   * rename-aside under `legacy_alter_table` -- the child DDL does
--     correctly keep pointing at the original name, but `DROP TABLE
--     <parent>_old` still raised FOREIGN KEY constraint failed.
-- What is left is the blunt, obviously-correct one: with every child table
-- momentarily empty, no rebuild can orphan anything. The rows are stashed
-- in TEMP tables (same transaction, dropped at the end) and put back
-- untouched, so ids and every column survive byte-identical.
--
-- ⚠️ Column definitions below are copied VERBATIM from 0004/0005's own DDL,
-- including the `pinned` columns 0010 appended by ALTER, with the one CHECK
-- widened. Drift here would not fail loudly -- a rebuild silently redefines
-- the table, so a dropped DEFAULT or a lost NOT NULL surfaces much later.

-- ------------------------------------------------- stash every child row
CREATE TEMP TABLE _stash_allowance_bound_version AS SELECT * FROM allowance_bound_version;
CREATE TEMP TABLE _stash_allowance_pause AS SELECT * FROM allowance_pause;
CREATE TEMP TABLE _stash_entry_allowance AS SELECT * FROM entry_allowance;
CREATE TEMP TABLE _stash_goal_extension AS SELECT * FROM goal_extension;
CREATE TEMP TABLE _stash_goal_review AS SELECT * FROM goal_review;
CREATE TEMP TABLE _stash_goal_reading AS SELECT * FROM goal_reading;
CREATE TEMP TABLE _stash_goal_link AS SELECT * FROM goal_link;

DELETE FROM allowance_bound_version;
DELETE FROM allowance_pause;
DELETE FROM entry_allowance;
DELETE FROM goal_extension;
DELETE FROM goal_review;
DELETE FROM goal_reading;
DELETE FROM goal_link;

-- ---------------------------------------------------------------- allowance
CREATE TABLE allowance_new (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    area_id        INTEGER NOT NULL REFERENCES area(id),
    name           TEXT NOT NULL,
    direction      TEXT NOT NULL CHECK (direction IN ('cap', 'floor')),
    period         TEXT NOT NULL CHECK (period IN ('day', 'week', 'month')),
    unit           TEXT NOT NULL CHECK (unit IN ('USD', 'POUNDS', 'CALORIES', 'MINUTES', 'GRAMS', 'FLUID_OUNCES', 'COUNT')),
    archived_from  TEXT,
    best_streak    INTEGER NOT NULL DEFAULT 0,
    created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    deleted_at     TEXT,
    pinned         INTEGER NOT NULL DEFAULT 0 CHECK (pinned IN (0, 1))
);

INSERT INTO allowance_new (id, area_id, name, direction, period, unit, archived_from, best_streak, created_at, deleted_at, pinned)
SELECT id, area_id, name, direction, period, unit, archived_from, best_streak, created_at, deleted_at, pinned FROM allowance;

DROP VIEW IF EXISTS allowance_live;
DROP TABLE allowance;
ALTER TABLE allowance_new RENAME TO allowance;

CREATE INDEX ix_allowance_area_id ON allowance (area_id);
CREATE VIEW allowance_live AS SELECT * FROM allowance WHERE deleted_at IS NULL;

-- -------------------------------------------------------------------- entry
CREATE TABLE entry_new (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    amount       INTEGER NOT NULL,
    unit         TEXT NOT NULL CHECK (unit IN ('USD', 'POUNDS', 'CALORIES', 'MINUTES', 'GRAMS', 'FLUID_OUNCES', 'COUNT')),
    occurred_on  TEXT NOT NULL,
    note         TEXT,
    created_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    voided_at    TEXT
);

INSERT INTO entry_new (id, amount, unit, occurred_on, note, created_at, voided_at)
SELECT id, amount, unit, occurred_on, note, created_at, voided_at FROM entry;

DROP VIEW IF EXISTS entry_live;
DROP TABLE entry;
ALTER TABLE entry_new RENAME TO entry;

CREATE INDEX ix_entry_occurred_on ON entry (occurred_on);
CREATE VIEW entry_live AS SELECT * FROM entry WHERE voided_at IS NULL;

-- --------------------------------------------------------------------- goal
CREATE TABLE goal_new (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    area_id              INTEGER NOT NULL REFERENCES area(id),
    name                 TEXT NOT NULL,
    kind                 TEXT NOT NULL CHECK (kind IN ('dated', 'open_ended')),
    target_date          TEXT,
    review_cadence_days  INTEGER,
    unit                 TEXT CHECK (unit IN ('USD', 'POUNDS', 'CALORIES', 'MINUTES', 'GRAMS', 'FLUID_OUNCES', 'COUNT')),
    measure_kind         TEXT CHECK (measure_kind IN ('sum', 'level')),
    start_value          INTEGER,
    target_value         INTEGER,
    achieved_at          TEXT,
    missed_at            TEXT,
    created_at           TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    deleted_at           TEXT,
    pinned               INTEGER NOT NULL DEFAULT 0 CHECK (pinned IN (0, 1))
);

INSERT INTO goal_new (id, area_id, name, kind, target_date, review_cadence_days, unit, measure_kind, start_value, target_value, achieved_at, missed_at, created_at, deleted_at, pinned)
SELECT id, area_id, name, kind, target_date, review_cadence_days, unit, measure_kind, start_value, target_value, achieved_at, missed_at, created_at, deleted_at, pinned FROM goal;

DROP VIEW IF EXISTS goal_live;
DROP TABLE goal;
ALTER TABLE goal_new RENAME TO goal;

CREATE INDEX ix_goal_area_id ON goal (area_id);
CREATE VIEW goal_live AS SELECT * FROM goal WHERE deleted_at IS NULL;

-- ----------------------------------------------- put every child row back
INSERT INTO allowance_bound_version SELECT * FROM _stash_allowance_bound_version;
INSERT INTO allowance_pause SELECT * FROM _stash_allowance_pause;
INSERT INTO entry_allowance SELECT * FROM _stash_entry_allowance;
INSERT INTO goal_extension SELECT * FROM _stash_goal_extension;
INSERT INTO goal_review SELECT * FROM _stash_goal_review;
INSERT INTO goal_reading SELECT * FROM _stash_goal_reading;
INSERT INTO goal_link SELECT * FROM _stash_goal_link;

DROP TABLE _stash_allowance_bound_version;
DROP TABLE _stash_allowance_pause;
DROP TABLE _stash_entry_allowance;
DROP TABLE _stash_goal_extension;
DROP TABLE _stash_goal_review;
DROP TABLE _stash_goal_reading;
DROP TABLE _stash_goal_link;
