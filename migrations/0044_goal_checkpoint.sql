-- 0044_goal_checkpoint.sql
--
-- A Checkpoint (ticket 147b; CONTEXT.md "Checkpoint"; LVTM-0038 as amended
-- 2026-11-14): a dated target that serves one Dated Goal, one level deep.
--
-- ## Its own table, not a `goal` row
--
-- A Checkpoint is judged automatically at its date. It never goes Overdue,
-- never asks, cannot be extended and carries no Readings, so it shares no
-- behaviour with a Goal. Stored here, the Overdue scan, the Check-in's Goal
-- questions and the bot's list of Measured Goals (all of which read
-- `goal_live`) cannot pick one up by accident, and "one level deep" is
-- structural: nothing here can own a Checkpoint.
--
-- ## Nothing derived is stored (LVTM-0006)
--
-- `met`/`missed` is a fold at read time (`core.goal_checkpoint_folds`): a
-- weight Checkpoint reads its Goal's own Reading log, a strength one reads
-- the Gain fold (LVTM-0039). There is no verdict column.
--
-- `target_value` is a scaled integer in the Goal's unit (LVTM-0007),
-- required for `weight` and NULL for `strength`. It is a plain column, not
-- versioned: no closed-period fold reads it (LVTM-0024's test), and it may
-- only be edited before its `due_on` (core refuses after), so a finished
-- window's verdict never moves.
--
-- ⚠️ Enforced in `core.goal_checkpoints`, not here, because SQLite cannot
-- CHECK across tables: the owning Goal is a live Dated Goal, and `due_on`
-- falls on or before its `target_date`.
--
-- The migration runner (core/db.py) wraps this file in one atomic
-- transaction with schema_version bookkeeping.
CREATE TABLE goal_checkpoint (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    goal_id       INTEGER NOT NULL REFERENCES goal(id),
    kind          TEXT NOT NULL CHECK (kind IN ('weight', 'strength')),
    due_on        TEXT NOT NULL CHECK (due_on GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    target_value  INTEGER,
    created_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    deleted_at    TEXT,
    CHECK ((kind = 'weight') = (target_value IS NOT NULL))
);

CREATE UNIQUE INDEX ux_goal_checkpoint_live
    ON goal_checkpoint (goal_id, kind, due_on)
    WHERE deleted_at IS NULL;

CREATE VIEW goal_checkpoint_live AS
    SELECT * FROM goal_checkpoint WHERE deleted_at IS NULL;
