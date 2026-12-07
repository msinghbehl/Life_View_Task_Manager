-- 0010_pinned_columns.sql
--
-- Additive-only: adds a `pinned` flag to every entity kind a view surface
-- can pin (ticket 27; CONTEXT.md "Pinned") -- Habit, Allowance, Goal and
-- Area. `pinned` lives on the entity row itself, never on `view`
-- (LVTM-0010's own test: "if something wants to live on a view row, it
-- almost always belongs on the entity row instead -- that is where
-- `pinned` went").
--
-- A pinned entity sorts first on *every* surface it appears on, from one
-- write to its own row -- never a per-view setting, so pinning is not
-- duplicated per saved view. Toggled by core/pinning.py, which is a new
-- module rather than an edit to core/habits.py, core/allowances.py,
-- core/goals.py or core/areas.py -- those phase 1-5 files are left
-- untouched by this phase except for this narrow, additive column.
--
-- No BEGIN/COMMIT here: the migration runner (core/db.py) wraps this
-- file's statements together with its own schema_version bookkeeping in
-- one atomic transaction, so applying a migration and recording it can
-- never be split by a crash.

ALTER TABLE habit     ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0 CHECK (pinned IN (0, 1));
ALTER TABLE allowance ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0 CHECK (pinned IN (0, 1));
ALTER TABLE goal      ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0 CHECK (pinned IN (0, 1));
ALTER TABLE area      ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0 CHECK (pinned IN (0, 1));
