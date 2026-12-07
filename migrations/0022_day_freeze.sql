-- 0022_day_freeze.sql
--
-- A whole day declared off (ticket 83). Every Habit and Allowance is
-- treated as paused for that day: nothing is due, nothing is forgone, no
-- streak breaks -- and anything logged anyway still earns, because
-- LVTM-0024's "met wins over paused" already settles that and needed no
-- change here.
--
-- ⚠️ ONE row, not a pause row per entity. A freeze written as 30
-- `habit_pause`/`allowance_pause` rows would need all 30 voided to undo,
-- and would silently fail to cover any Habit created afterwards. Stored
-- once, the freeze is a property of the DAY, so it covers whatever exists
-- when the fold runs.
--
-- ⚠️ This is a **declared fact**, not a derived number, so storing it is
-- not an LVTM-0006 violation: "I took Thursday off" is an input to the
-- folds, exactly like a completion or a pause, never an output of one.
-- Nothing derived from it is stored -- the six heatmap states, the
-- streaks and the XP all still fold fresh on every read.
--
-- ⚠️ Soft-delete only (LVTM-0002): un-freezing voids the row and leaves
-- it, so "this day was frozen and then un-frozen" stays legible instead
-- of vanishing.
--
-- Tasks are deliberately NOT covered. A dated Task's due date is
-- versioned, so "don't count today" and "move the deadline" are two
-- different acts and LVTM-0025 forbids inferring one from the other.
-- Freezing a past day is likewise refused in `core/day_freeze.py` rather
-- than here -- it would move a closed verdict, which is a Correction.

CREATE TABLE day_freeze (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    day         TEXT NOT NULL,
    reason      TEXT,
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    voided_at   TEXT
);

-- One live freeze per day. A second freeze of the same day is refused in
-- `core.day_freeze.freeze_day` with a reason, rather than silently
-- inserting a duplicate that would then need two voids to undo.
CREATE UNIQUE INDEX ux_day_freeze_live_day
    ON day_freeze (day) WHERE voided_at IS NULL;

CREATE INDEX ix_day_freeze_day ON day_freeze (day);
