-- 0025_pause_reason.sql
--
-- A Pause gains a `reason` and a `source` (ticket 98), which
-- `day_freeze` (0022) has had since the day it shipped and the two pause
-- tables never did. Freezing ONE commitment was strictly less
-- accountable than freezing the entire day, which is backwards.
--
-- ⚠️ **The reason is not the honesty mechanism, and must never be made
-- into one.** It is self-reported justification, written by the only
-- reader, at the moment of maximum motivation to justify. LVTM-0014
-- already refuses to let a self-reported *magnitude* price anything
-- ("overshoot is recorded and displayed but never priced, because that
-- would pay you to log it smaller"); a self-reported *reason* is the
-- same class of input and gets the same treatment -- recorded and
-- displayed, never folded.
--
-- What keeps a freeze honest is the CLOCK (a freeze of a still-winnable
-- day is a prediction; one taken after you know you missed is a verdict
-- edit -- ticket 84) and VISIBILITY (the freeze count folds out of this
-- table and renders beside the streak it protected). The reason exists
-- to make the count *readable* -- six freezes saying "travelling" is a
-- schedule problem, six saying "too tired" is a commitment problem.
--
-- ⚠️ Nullable, deliberately. Every pause written before this migration
-- carries NULL honestly rather than being backfilled with a sentence
-- nobody wrote -- the same choice 0023 made for `source`.

-- The CHECK form matches 0023's exactly: a NULL `source` passes, because
-- SQLite fails a CHECK only on FALSE and `NULL IN (...)` is NULL. Same
-- idiom, same table family -- not a second convention.
ALTER TABLE habit_pause
    ADD COLUMN reason TEXT;
ALTER TABLE habit_pause
    ADD COLUMN source TEXT CHECK (source IN ('bot', 'web', 'script'));

ALTER TABLE allowance_pause
    ADD COLUMN reason TEXT;
ALTER TABLE allowance_pause
    ADD COLUMN source TEXT CHECK (source IN ('bot', 'web', 'script'));
