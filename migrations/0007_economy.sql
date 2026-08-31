-- 0007_economy.sql
--
-- The XP economy's only stored tables (ticket 26; LVTM-0012, LVTM-0013,
-- LVTM-0026, LVTM-0027). ⚠️ There is no `ledger` table here, and there
-- must never be one -- see core/economy_price.py's module docstring.
--
-- Three tables:
--
-- 1. `xp_rate` -- the base XP-per-unit rate for each earn event, an
--    as-of-the-date Version side-table (LVTM-0024's general shape,
--    mirroring `habit_schedule_version`/`allowance_bound_version`).
--    Never overwritten, only appended (LVTM-0013/LVTM-0026): retuning a
--    rate must never re-price a past month.
--
-- 2. `entity_weight` -- the effort multiplier (1 light, 2 standard, 3
--    heavy), set *per commitment* (CONTEXT.md "Weight" -- a Habit, an
--    Allowance, a Goal and a Task each carry their own, not one
--    global-per-kind value), keyed `(entity_kind, entity_id,
--    effective_from)`. Same Version-table shape and the same
--    never-overwritten rule. An entity with no explicit row here prices
--    at the documented default (`core/xp_rates.py`'s `DEFAULT_WEIGHT`,
--    standard = 2) rather than raising, so every commitment is priced
--    from day one with no mandatory setup step.
--
-- 3. `economy_state` -- LVTM-0027's third and last stored high-water
--    mark, `xp_high_water`: the global scalar peak of all-time positive
--    XP deltas, behind the Level. A one-row table (id is CHECKed to 1)
--    rather than a bare `PRAGMA user_version`-style value, so it reads
--    and writes through ordinary SQL like every other stored figure in
--    this schema, and `tests/test_no_stored_counters.py`-style
--    schema-inspection can find it by name.
--
-- No BEGIN/COMMIT here: the migration runner (core/db.py) wraps this
-- file's statements together with its own schema_version bookkeeping in
-- one atomic transaction, so applying a migration and recording it can
-- never be split by a crash.

CREATE TABLE xp_rate (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    event          TEXT NOT NULL CHECK (
        event IN ('habit_completion', 'allowance_period_met', 'goal_achieved', 'task_completed')
    ),
    xp             INTEGER NOT NULL,
    effective_from TEXT NOT NULL
);

CREATE INDEX ix_xp_rate_event_effective_from ON xp_rate (event, effective_from);

-- Seeded defaults (09's own worked figures — "every number below is a
-- default", tunable later by appending, never by editing these rows).
-- `effective_from` is a fixed, far-past date, not "now" — a seed row is
-- system configuration laid down once at migration time, not a
-- business event, so this is not the "no wall-clock calls" convention
-- being violated (that convention governs core/ functions, not a
-- one-time schema seed, exactly like 0001_area.sql's seeded rows).
INSERT INTO xp_rate (event, xp, effective_from) VALUES
    ('habit_completion',       5,   '2020-01-01'),
    ('allowance_period_met',   5,   '2020-01-01'),
    ('goal_achieved',        100,   '2020-01-01'),
    ('task_completed',         5,   '2020-01-01');

CREATE TABLE entity_weight (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_kind    TEXT NOT NULL CHECK (entity_kind IN ('habit', 'allowance', 'goal', 'task')),
    entity_id      INTEGER NOT NULL,
    weight         INTEGER NOT NULL CHECK (weight IN (1, 2, 3)),
    effective_from TEXT NOT NULL
);

CREATE INDEX ix_entity_weight_lookup ON entity_weight (entity_kind, entity_id, effective_from);

CREATE TABLE economy_state (
    id             INTEGER PRIMARY KEY CHECK (id = 1),
    xp_high_water  INTEGER NOT NULL DEFAULT 0
);

INSERT INTO economy_state (id, xp_high_water) VALUES (1, 0);
