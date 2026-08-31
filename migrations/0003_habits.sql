-- 0003_habits.sql
--
-- Creates the Habit entity (ticket 24), its schedule Version side-table
-- (LVTM-0024), its Completion log and its Pause interval table, plus the
-- `_live` read view (LVTM-0002).
--
-- No BEGIN/COMMIT here: the migration runner (core/db.py) wraps this
-- file's statements together with its own schema_version bookkeeping in
-- one atomic transaction, so applying a migration and recording it can
-- never be split by a crash.

CREATE TABLE habit (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    area_id      INTEGER NOT NULL REFERENCES area(id),
    name         TEXT NOT NULL,

    -- The day an N-per-week Habit's anchored 7-day week grid is fixed to
    -- (LVTM-0008 "Anchor"), NULL for a weekday-set Habit (each scheduled
    -- day is its own period; there is no week grid to anchor).
    --
    -- Kept as a plain column here, not on habit_schedule_version, even
    -- though LVTM-0024's own test ("does the closed-period fold read
    -- it?") answers yes. LVTM-0024 lists it explicitly as an exception:
    -- "Habit anchor_weekday [frozen]" -- schedule_kind can never change
    -- (refused, not versioned, see the CHECK below and core/habits.py),
    -- so the anchor structurally can never change either. There is
    -- nothing to version because there is nothing that could ever
    -- supersede it.
    anchor_date  TEXT,

    -- LVTM-0006's/LVTM-0027's single stored exception, per entity: the
    -- fold's peak, never the fold itself. Moved only by
    -- core/habits.py's `_advance_best_streak` (max(stored, fold) --
    -- ordinary progress and Backfill both use this, held-never-lowered)
    -- and `correct_schedule` (a pure re-fold, may FALL). Nothing else in
    -- this schema is allowed to look like this column -- see
    -- tests/test_no_stored_counters.py.
    best_streak  INTEGER NOT NULL DEFAULT 0,

    created_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    deleted_at   TEXT
);

CREATE VIEW habit_live AS
    SELECT * FROM habit WHERE deleted_at IS NULL;

CREATE INDEX ix_habit_area_id ON habit (area_id);

-- The schedule Version side-table (LVTM-0024). `schedule_kind` never
-- changes across a Habit's own version rows -- switching between
-- weekday_set and n_per_week is refused outright by core/habits.py
-- (archive and create a new Habit instead), never appended as a new
-- version. Exactly one of `weekdays`/`n_per_week` is populated per row,
-- matching whichever kind that row is.
CREATE TABLE habit_schedule_version (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    habit_id       INTEGER NOT NULL REFERENCES habit(id),
    schedule_kind  TEXT NOT NULL CHECK (schedule_kind IN ('weekday_set', 'n_per_week')),

    -- Comma-separated ints 0-6 (Mon=0..Sun=6), e.g. "0,2,4" for
    -- Mon/Wed/Fri, "0,1,2,3,4,5,6" for daily. Populated iff
    -- schedule_kind = 'weekday_set'.
    weekdays       TEXT,

    -- The target count per anchored 7-day week. Populated iff
    -- schedule_kind = 'n_per_week'.
    n_per_week     INTEGER,

    -- Read as-of-the-date, never as-of-now (LVTM-0024). The very first
    -- version's effective_from is the Habit's own creation/start date,
    -- not a Supersede boundary.
    effective_from TEXT NOT NULL,

    CHECK ((schedule_kind = 'weekday_set') = (weekdays IS NOT NULL)),
    CHECK ((schedule_kind = 'n_per_week') = (n_per_week IS NOT NULL)),
    CHECK (n_per_week IS NULL OR n_per_week >= 1)
);

CREATE INDEX ix_habit_schedule_version_habit_id ON habit_schedule_version (habit_id);

-- At most one *live* Completion per Habit per date (CONTEXT.md
-- "Completion"). A partial unique index rather than an
-- application-level check: it holds even under a concurrent write (this
-- is a single-user system reached only via one bot process and one API
-- process sharing one SQLite file, so the belt-and-suspenders cost is a
-- single index, not a second code path to keep in sync) and it mirrors
-- this project's own established convention --
-- ux_area_unsorted_singleton in 0001_area.sql is the same
-- partial-unique-index shape for the same reason (see core/areas.py's
-- module docstring).
CREATE TABLE habit_completion (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    habit_id      INTEGER NOT NULL REFERENCES habit(id),
    completed_on  TEXT NOT NULL,
    created_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),

    -- Voidable, never hard-deleted (LVTM-0002, CONTEXT.md "Void") -- a
    -- mis-logged completion is marked void, and the fold skips it.
    voided_at     TEXT
);

CREATE UNIQUE INDEX ux_habit_completion_live_date
    ON habit_completion (habit_id, completed_on)
    WHERE voided_at IS NULL;

CREATE INDEX ix_habit_completion_habit_id ON habit_completion (habit_id);

-- An append-only dated interval, never a `paused_from`/`paused_until`
-- column pair on `habit` itself -- a second holiday must never be able
-- to erase the first (LVTM-0024, CONTEXT.md "Pause"). `paused_until
-- IS NULL` means paused indefinitely.
CREATE TABLE habit_pause (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    habit_id      INTEGER NOT NULL REFERENCES habit(id),
    paused_from   TEXT NOT NULL,
    paused_until  TEXT,
    voided_at     TEXT,
    created_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),

    CHECK (paused_until IS NULL OR paused_until >= paused_from)
);

CREATE INDEX ix_habit_pause_habit_id ON habit_pause (habit_id);
