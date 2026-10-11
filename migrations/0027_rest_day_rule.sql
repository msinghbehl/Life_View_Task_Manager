-- 0027_rest_day_rule.sql
--
-- A standing "Saturdays are rest days" rule (ticket 103).
--
-- ⚠️ **A rest day is NOT a recurring freeze**, and the difference is the
-- whole reason this is its own concept rather than a loop over
-- `freeze_day`.
--
-- `core.versions.any_pause_covers` asks "does any pause overlap this
-- period", so a single frozen day pauses the WHOLE period containing it.
-- Measured before building:
--
--     3-per-week Habit, week of Tue 09-22 .. Mon 09-28
--       0 of 3 done, one Saturday frozen  -> outcome = paused, forgone 0
--
-- That is defensible for a one-off ("I was travelling Thursday"). Applied
-- every Saturday it is catastrophic: every week contains a Saturday, so
-- every n-per-week Habit and every weekly/monthly Allowance would be
-- permanently excused. Gym, Daily steps, Go to the workplace, Cook
-- dinner and Call family would never be owed again.
--
-- So a rest day excuses **only a period that IS that single day** -- a
-- day-cadence Habit, a day-period Allowance. A week that merely contains
-- a rest day still owes its three gym sessions; you just do them on the
-- other six days. "A rest day removes that DAY's obligation, never that
-- WEEK's."
--
-- ⚠️ Versioned, because `mark(day) = satisfied / required` reads it --
-- LVTM-0024's test, applied exactly as it was to `habit.state` and
-- `allowance.active`. A mutable column would silently rewrite every past
-- Saturday's verdict the moment the rule changed. Rows are APPENDED with
-- a new `effective_from` and resolved as-of-the-date, never overwritten.
--
-- ⚠️ Anything logged on a rest day still EARNS. That needs no code here:
-- LVTM-0024's "met wins over paused" already decides a met period is MET
-- even when a pause covers it, which is exactly the user's request --
-- *"I still want to see if I can do some of the things this day and earn
-- experience from it"*.
--
-- ⚠️ Tasks are not covered, matching `day_freeze` (0022) deliberately: a
-- dated Task's due date is versioned, so "don't count today" and "move
-- the deadline" are two different acts (LVTM-0025).

CREATE TABLE rest_day_rule (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    -- Comma-separated ISO weekday numbers, Monday=0 .. Sunday=6. An
    -- EMPTY string is meaningful and is how the rule is turned off: it
    -- appends "from here on, no rest days" rather than deleting history.
    weekdays       TEXT    NOT NULL,
    effective_from TEXT    NOT NULL,
    created_at     TEXT    NOT NULL,
    source         TEXT    CHECK (source IN ('bot', 'web', 'script'))
);

CREATE INDEX idx_rest_day_rule_effective ON rest_day_rule (effective_from, id);
