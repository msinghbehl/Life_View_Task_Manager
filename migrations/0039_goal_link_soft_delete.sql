-- 0039_goal_link_soft_delete.sql
--
-- The web can now link and unlink a Habit/Allowance to a Goal. Until now
-- the only unlinker was `core.goal_progress.unlink_from_goal`, which
-- DELETEd the row (0005 called `goal_link` "a pure relation").
--
-- ## Why soft-delete after all
--
-- LVTM-0002: never hard-delete. A link is configuration a person made by
-- hand; unlinking by mistake should leave a trace, and the row's
-- `created_at` is the only record of when a thing started serving a Goal.
-- Nothing in the economy folds this table (a link does not price
-- anything, LVTM-0024's test), so a plain mutable `deleted_at` is enough;
-- no version side-table.
--
-- ## The unique index becomes partial
--
-- `ux_goal_link_unique` (0005) forbade a second row for the same
-- (goal, kind, entity). Once unlinked rows stay, re-linking must be able
-- to insert a fresh live row beside the tombstone, so uniqueness now
-- binds live rows only.
--
-- ⚠️ `goal_link_live` is the read view (LVTM-0002). Every reader goes
-- through it; a reader that selects `goal_link` directly sees tombstones.
--
-- The migration runner (core/db.py) wraps this file in one atomic
-- transaction with schema_version bookkeeping.
ALTER TABLE goal_link ADD COLUMN deleted_at TEXT;

DROP INDEX ux_goal_link_unique;
CREATE UNIQUE INDEX ux_goal_link_unique
    ON goal_link (goal_id, entity_kind, entity_id)
    WHERE deleted_at IS NULL;

CREATE VIEW goal_link_live AS
    SELECT * FROM goal_link WHERE deleted_at IS NULL;
