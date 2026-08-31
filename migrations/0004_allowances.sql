-- 0004_allowances.sql
--
-- Creates the Allowance entity (ticket 24), its bound Version side-table
-- (LVTM-0024), its Entry log (many-to-many with Allowances, never an
-- Item), its Pause interval table, and the `_live` read views
-- (LVTM-0002).
--
-- No BEGIN/COMMIT here: the migration runner (core/db.py) wraps this
-- file's statements together with its own schema_version bookkeeping in
-- one atomic transaction, so applying a migration and recording it can
-- never be split by a crash.

CREATE TABLE allowance (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    area_id        INTEGER NOT NULL REFERENCES area(id),
    name           TEXT NOT NULL,

    -- Fixed at creation, never editable (LVTM-0024): Cap<->Floor changes
    -- what a period *is*, so there is no continuity to version. Refused
    -- in core/allowances.py, pointing at Archive.
    direction      TEXT NOT NULL CHECK (direction IN ('cap', 'floor')),

    -- Fixed at creation, never editable, for the same reason as
    -- direction: day<->week<->month changes the period grid itself.
    period         TEXT NOT NULL CHECK (period IN ('day', 'week', 'month')),

    unit           TEXT NOT NULL CHECK (unit IN ('USD', 'POUNDS', 'CALORIES', 'MINUTES', 'GRAMS', 'COUNT')),

    -- No `active` flag (LVTM-0024) -- ending an Allowance sets this
    -- date instead. Due before this date, not due from it.
    archived_from  TEXT,

    -- LVTM-0006's/LVTM-0027's single stored exception, per entity: the
    -- fold's peak, never the fold itself. See habit.best_streak's
    -- comment in 0003_habits.sql for the identical reasoning, mirrored
    -- here for Allowance.
    best_streak    INTEGER NOT NULL DEFAULT 0,

    created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    deleted_at     TEXT
);

CREATE VIEW allowance_live AS
    SELECT * FROM allowance WHERE deleted_at IS NULL;

CREATE INDEX ix_allowance_area_id ON allowance (area_id);

-- The bound Version side-table (LVTM-0024) -- a divisible quantity, so a
-- Supersede always lands at the next *day* boundary and a spanning
-- period is judged against the day-weighted blend (core/versions.py).
CREATE TABLE allowance_bound_version (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    allowance_id   INTEGER NOT NULL REFERENCES allowance(id),
    amount         INTEGER NOT NULL,
    effective_from TEXT NOT NULL
);

CREATE INDEX ix_allowance_bound_version_allowance_id ON allowance_bound_version (allowance_id);

-- Append-only, voidable, direction-neutral, and NEVER an Item
-- (CONTEXT.md "Entry"). Carries its own unit and amount -- unlike a
-- Reading (ticket 25/phase 4), which names exactly one Goal and
-- inherits that Goal's unit, an Entry may name several Allowances at
-- once via entry_allowance below.
CREATE TABLE entry (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    amount       INTEGER NOT NULL,
    unit         TEXT NOT NULL CHECK (unit IN ('USD', 'POUNDS', 'CALORIES', 'MINUTES', 'GRAMS', 'COUNT')),
    occurred_on  TEXT NOT NULL,
    note         TEXT,
    created_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    voided_at    TEXT
);

CREATE VIEW entry_live AS
    SELECT * FROM entry WHERE voided_at IS NULL;

CREATE INDEX ix_entry_occurred_on ON entry (occurred_on);

-- Many-to-many: one Entry may count fully against several Allowances at
-- once (CONTEXT.md "Entry" -- "Takeaways inside Frivolous"). There is no
-- `Unsorted`-style fallback here: core/allowances.py's `create_entry`
-- rejects an empty `allowance_ids` outright, so this table can never
-- hold an orphaned Entry with zero links by construction.
CREATE TABLE entry_allowance (
    entry_id     INTEGER NOT NULL REFERENCES entry(id),
    allowance_id INTEGER NOT NULL REFERENCES allowance(id),
    PRIMARY KEY (entry_id, allowance_id)
);

CREATE INDEX ix_entry_allowance_allowance_id ON entry_allowance (allowance_id);

-- Same shape as habit_pause (0003_habits.sql), deliberately kept as a
-- separate table rather than a shared one: Shield pools are strictly
-- separate per entity (CONTEXT.md "Shield"), and giving Habit and
-- Allowance separate pause tables mirrors that same firewall rather
-- than introducing a polymorphic `entity_type` column. The
-- interval-overlap *math* is shared instead, via
-- core.versions.any_pause_covers -- see that module's docstring.
CREATE TABLE allowance_pause (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    allowance_id  INTEGER NOT NULL REFERENCES allowance(id),
    paused_from   TEXT NOT NULL,
    paused_until  TEXT,
    voided_at     TEXT,
    created_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),

    CHECK (paused_until IS NULL OR paused_until >= paused_from)
);

CREATE INDEX ix_allowance_pause_allowance_id ON allowance_pause (allowance_id);
