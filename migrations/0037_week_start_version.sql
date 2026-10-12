-- 0037_week_start_version.sql
--
-- Makes the weekly Allowance boundary a VERSIONED field (ticket 122).
--
-- LVTM-0008 fixed it at Sunday-start on the reasoning that an Allowance
-- week "reconciles against an external calendar, so matching the phone's
-- own calendar is the consistent choice". That argument survives; the
-- premise did not. The user's week is Monday-Sunday, so Monday-start IS
-- matching their calendar.
--
-- ⚠️ **The boundary is a fold input, so changing it in place rewrites
-- history.** Measured on the live database before building this:
--
--     Masturbation   Sun-start  met met FAIL FAIL
--                    Mon-start  FAIL met met FAIL
--     Dining out     Sun-start  met met FAIL FAIL
--                    Mon-start  met met met FAIL
--
-- Two of three Allowances get different CLOSED verdicts, and streaks,
-- XP and the heatmap all move with them. That is exactly the retroactive
-- erasure LVTM-0024 exists to rule out, and exactly why this is a
-- version table rather than a changed constant.
--
-- ⚠️ **An absent row means Sunday.** Every database that existed before
-- this migration was Sunday-start, and seeding a synthetic "Sunday from
-- the beginning of time" row would assert a decision nobody made. The
-- resolver treats "no version in force" as Sunday, which is what was
-- true.
--
-- ⚠️ **Switching leaves an unavoidable orphan.** Sunday-weeks and
-- Monday-weeks cannot tile across a seam: the last old-regime period is
-- clipped to end the day before the new regime starts, which for a
-- Sunday->Monday change is a single day. A one-day period judged against
-- a weekly bound is meaningless, so the clipped remnant is frozen rather
-- than scored -- CLAUDE.md's "a period never holds two verdicts" read
-- the only way it can be honoured here.

CREATE TABLE week_start_version (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    -- `date.weekday()` numbering: Monday=0 .. Sunday=6, the same
    -- convention `rest_day_rule` and the weekday_set schedule use, so
    -- the three never need translating between each other.
    weekday        INTEGER NOT NULL CHECK (weekday BETWEEN 0 AND 6),
    effective_from TEXT    NOT NULL,
    created_at     TEXT    NOT NULL,
    source         TEXT    CHECK (source IN ('bot', 'web', 'script'))
);

CREATE INDEX idx_week_start_version_effective
    ON week_start_version (effective_from, id);
