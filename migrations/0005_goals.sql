-- 0005_goals.sql
--
-- Creates the Goal entity (ticket 25; CONTEXT.md "Commitments" ->
-- "Goal"), its Extend history, its Review log (Open-ended Goals only),
-- its Reading log (Measured Goals only) and the Task/Habit/Allowance
-- link table, plus the `_live` read views (LVTM-0002).
--
-- ⚠️ There is no `current_value` column anywhere in this migration --
-- see core/goal_readings.py's `current_value`, folded from goal_reading
-- on every read (LVTM-0011). There is also no `slip_count` column (see
-- goal_extension below) and no `stalled`/`is_overdue` column -- both are
-- derived reads, never stored (LVTM-0006).
--
-- No BEGIN/COMMIT here: the migration runner (core/db.py) wraps this
-- file's statements together with its own schema_version bookkeeping in
-- one atomic transaction, so applying a migration and recording it can
-- never be split by a crash.

CREATE TABLE goal (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    area_id              INTEGER NOT NULL REFERENCES area(id),
    name                 TEXT NOT NULL,

    kind                 TEXT NOT NULL CHECK (kind IN ('dated', 'open_ended')),

    -- Dated Goal only; NULL for Open-ended. Not versioned (LVTM-0024):
    -- Goals have no closed-period fold at all, so nothing ever reads
    -- this as-of a past date -- an ordinary in-place edit is correct,
    -- and `extend_goal` (core/goals.py) is exactly that edit, recorded
    -- permanently on the side in `goal_extension` below.
    target_date          TEXT,

    -- Open-ended Goal only; NULL once converted to Dated
    -- (`convert_to_dated` clears it going forward -- core/goals.py).
    review_cadence_days  INTEGER,

    -- Measured Goal fields (LVTM-0011) -- all four are all-or-nothing:
    -- either every one is set (a Measured Goal) or none are (a
    -- qualitative Goal, which falls to the Task-share rung of the
    -- progress ladder, or plain Active/Achieved). Kept inline rather
    -- than a 1:1 side-table: LVTM-0011's own ADR sketches the shape this
    -- way (`Goal { …, start_value?, target_value?, unit?, measure_kind? }`),
    -- and a side-table would buy nothing here -- these fields are set
    -- once at creation and never independently superseded; `target_value`
    -- is explicitly *not* versioned (LVTM-0024), since no closed-period
    -- fold reads it.
    unit                 TEXT CHECK (unit IN ('USD', 'POUNDS', 'CALORIES', 'MINUTES', 'GRAMS', 'COUNT')),
    measure_kind         TEXT CHECK (measure_kind IN ('sum', 'level')),
    start_value          INTEGER,
    target_value         INTEGER,

    -- Explicit-only, never auto-set (LVTM-0011's "nothing auto-closes on
    -- reaching the target"; CONTEXT.md "Overdue"). Set only by
    -- core/goals.py's `mark_achieved`/`mark_missed`.
    achieved_at          TEXT,
    missed_at            TEXT,

    created_at           TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    deleted_at           TEXT,

    CHECK (
        (kind = 'dated'      AND target_date IS NOT NULL AND review_cadence_days IS NULL)
        OR
        (kind = 'open_ended' AND target_date IS NULL     AND review_cadence_days IS NOT NULL)
    ),

    CHECK (
        (unit IS NULL AND measure_kind IS NULL AND start_value IS NULL AND target_value IS NULL)
        OR
        (unit IS NOT NULL AND measure_kind IS NOT NULL AND start_value IS NOT NULL AND target_value IS NOT NULL)
    ),

    CHECK (achieved_at IS NULL OR missed_at IS NULL)
);

CREATE VIEW goal_live AS
    SELECT * FROM goal WHERE deleted_at IS NULL;

CREATE INDEX ix_goal_area_id ON goal (area_id);

-- Extend's permanent history (CONTEXT.md "Extend"/"Slip count") --
-- append-only, and deliberately carries no `slip_count` column of its
-- own anywhere on `goal`: the count is a trivial `COUNT(*)` fold over
-- this table (core/goals.py's `slip_count`), and storing it separately
-- would be the exact "no stored counter" bug LVTM-0006 exists to
-- prevent -- the count of rows in an append-only table is always
-- derivable, never a fact that needs its own column.
CREATE TABLE goal_extension (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    goal_id          INTEGER NOT NULL REFERENCES goal(id),
    old_target_date  TEXT NOT NULL,
    new_target_date  TEXT NOT NULL,
    reason           TEXT NOT NULL,
    created_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX ix_goal_extension_goal_id ON goal_extension (goal_id);

-- One row per Review event on an Open-ended Goal (CONTEXT.md "Review").
-- `Stalled` is never stored here or anywhere else -- core/goal_readings.py's
-- `is_stalled` folds this log against the Goal's cadence on every read
-- (LVTM-0006). A review event's mere presence in its window is what
-- matters for Stalled, regardless of `outcome` -- see that function's
-- docstring.
CREATE TABLE goal_review (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    goal_id      INTEGER NOT NULL REFERENCES goal(id),
    reviewed_on  TEXT NOT NULL,
    outcome      TEXT NOT NULL CHECK (outcome IN ('progress_logged', 'date_set', 'missed')),
    created_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX ix_goal_review_goal_id ON goal_review (goal_id);

-- Append-only, voidable, goal-lifetime-scoped -- deliberately NOT an
-- Entry (LVTM-0011, CONTEXT.md "Reading"): an Entry is period-scoped and
-- may name several Allowances; a Reading names exactly one Goal and has
-- no periods at all. Carries no unit of its own -- it inherits the
-- Goal's, because a second copy could only ever disagree.
CREATE TABLE goal_reading (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    goal_id      INTEGER NOT NULL REFERENCES goal(id),
    amount       INTEGER NOT NULL,
    occurred_on  TEXT NOT NULL,
    note         TEXT,
    created_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    voided_at    TEXT
);

CREATE VIEW goal_reading_live AS
    SELECT * FROM goal_reading WHERE voided_at IS NULL;

CREATE INDEX ix_goal_reading_goal_id ON goal_reading (goal_id);
CREATE INDEX ix_goal_reading_occurred_on ON goal_reading (occurred_on);

-- Many-to-many: Tasks, Habits and Allowances all link to Goals, most to
-- none (CONTEXT.md, LVTM-0019). A Task/Habit/Allowance may link to
-- several Goals, and a Goal may hold several links of the same kind. No
-- M2M table for Readings -- a Reading names exactly one Goal directly
-- via goal_reading.goal_id (LVTM-0011). Not a log of an event and
-- carries no `voided_at` -- like `entry_allowance`, it is a pure
-- relation: "linked" or "not linked", never a fact that itself needs
-- correcting after the fact (unlinking removes the row outright).
CREATE TABLE goal_link (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    goal_id      INTEGER NOT NULL REFERENCES goal(id),
    entity_kind  TEXT NOT NULL CHECK (entity_kind IN ('task', 'habit', 'allowance')),
    entity_id    INTEGER NOT NULL,
    created_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE UNIQUE INDEX ux_goal_link_unique ON goal_link (goal_id, entity_kind, entity_id);
CREATE INDEX ix_goal_link_goal_id ON goal_link (goal_id);
