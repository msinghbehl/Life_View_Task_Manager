-- 0017_task_due_date_version.sql
--
-- Fixes a reproduced correctness bug: `item.due_date` decides whether a
-- period was due at all -- CLAUDE.md names this exact field alongside
-- `Habit.state`/`Allowance.active` -- so LVTM-0024's own test ("does
-- mark(day) = satisfied/required read it?") applies to it exactly as it
-- already applies to a Habit's schedule (`habit_schedule_version`,
-- 0003_habits.sql) and an Allowance's bound (`allowance_bound_version`,
-- 0004_allowances.sql). It never got the same side-table when ticket 23
-- shipped `item.due_date` as a plain mutable column, so an ordinary,
-- fully-legal `core.items.set_due_date` call could rewrite an
-- already-CLOSED day's history: postponing (or clearing) an overdue
-- Task's due date silently erased its Forgone XP and flipped its
-- heatmap Mark from `NONE_MET` back to `NOTHING_DUE`, exactly the
-- retroactive-erasure failure mode LVTM-0024 exists to rule out.
--
-- This table is the mirror of `habit_schedule_version`/
-- `allowance_bound_version` -- see `core/task_due_dates.py` for the
-- read/write side, and `core.versions.resolve_as_of` for the shared
-- as-of-the-date resolver every one of the three tables is read through.
--
-- ⚠️ **`item.due_date`/`item.due_date_set_at` are deliberately KEPT**,
-- unlike Habit/Allowance which have no such convenience column at all.
-- The two columns stay as plain, denormalized "current value" mirrors of
-- whichever version is most recently recorded here, synced immediately
-- on every write (`core/task_due_dates.py`) -- every LIVE read (the
-- Reminder scan in `notifier_ops/reminder.py`, the filtered-list widget
-- in `api_routes/widgets/lists.py`, `core.items.list_open_loop`,
-- `notifier_ops.facts.day_ahead_line`) needs to see an edit the instant
-- it is made, not delayed until a Version's own `effective_from` boundary
-- arrives -- a just-snoozed Reminder waiting until tomorrow to notice its
-- own new due time would simply never fire on time. Only the two CLOSED-
-- period folds -- `core.economy_goal_task_units.fold_task_economy` and
-- `core.heatmap._dated_tasks_due_on` -- are forbidden from reading
-- `item.due_date` directly; both now resolve through this table instead,
-- as-of the specific day being priced or marked, never as-of-now.
--
-- ⚠️ `due_date` may be NULL here, unlike `allowance_bound_version.amount`
-- -- a Task is dateless by default and a version legitimately records
-- "no longer due at all" (a clearing edit), which `habit`/`allowance`
-- have no equivalent of (both always hold a real value once created).
--
-- ⚠️ Unlike `habit_schedule_version`/`allowance_bound_version`, a Task's
-- *first* version does not necessarily land at the entity's own creation
-- date: most Tasks are captured dateless and many never receive a due
-- date at all, so a row here can first appear at `create_item` time or at
-- the first-ever `set_due_date` call, whichever happens first -- or
-- never. See `core/task_due_dates.py::establish_or_supersede_due_date`'s
-- docstring for the full establishment-vs-Supersede-vs-Correction shape.
--
-- Backfill: every existing Task's current `due_date` becomes its first
-- version, so no live data is lost or silently re-dated. Its
-- `effective_from` is `MIN(date(created_at), due_date)`, never
-- `date(created_at)` alone -- a Task captured *with* an already-past due
-- date (an ordinary "pay rent, was due last week" Telegram capture) must
-- have its version already in force as of that due date itself, or
-- `resolve_as_of` would never find it and the Task would read as having
-- never been overdue at all.
--
-- No BEGIN/COMMIT here: the migration runner (core/db.py) wraps this
-- file's statements together with its own schema_version bookkeeping in
-- one atomic transaction, so applying a migration and recording it can
-- never be split by a crash.

CREATE TABLE task_due_date_version (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id        INTEGER NOT NULL REFERENCES item(id),

    -- NULL means "recorded as dateless" as of this version -- a
    -- clearing edit, not merely "value not yet known".
    due_date       TEXT,

    -- Read as-of-the-date, never as-of-now (LVTM-0024).
    effective_from TEXT NOT NULL
);

CREATE INDEX ix_task_due_date_version_item_id ON task_due_date_version (item_id);

-- Backfill every existing Item's current due_date as its first version.
-- Only rows with a real due_date get one -- an Item that has always been
-- dateless has nothing to record and correctly gets zero version rows,
-- exactly the state a freshly captured dateless Task starts in today.
INSERT INTO task_due_date_version (item_id, due_date, effective_from)
SELECT id, due_date, MIN(date(created_at), due_date)
FROM item
WHERE due_date IS NOT NULL;
