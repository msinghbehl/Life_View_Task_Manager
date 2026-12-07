-- 0031_training_program_fixes.sql
--
-- Ticket 107b fix pass (validator ran 48 mutations, found 11 genuine
-- survivors; orchestrator independently reproduced H1/H3/M1). `migrations
-- /0030_training_program_session.sql` is FROZEN -- it already auto-applied
-- to the live DB (`schema_version` = 30) -- so every schema change this
-- fix pass needs lands here instead of touching it.
--
-- The migration runner (core/db.py) wraps this file's statements in one
-- atomic transaction with schema_version bookkeeping, so applying this
-- migration and recording it can never be split by a crash. No
-- BEGIN/COMMIT here for that reason.
--
-- ## H1 -- `logged_set.set_no` must be monotonic per `prescribed_set_id`
--
-- `core/training/session_log.py::log_set` computed `set_no` as `COUNT(live rows)
-- + 1`, which REUSES a set_no once a middle set is voided: log 3 sets
-- (set_no 1, 2, 3), void #2, log again -> the new set also gets set_no 3
-- (live set_nos [1, 3, 3]). Every test in the suite passed against both
-- the bug and the fix, which was itself the real defect. Fixed in code
-- to `COALESCE(MAX(set_no), 0) + 1` over ALL rows for this
-- `prescribed_set_id` -- voided included -- so numbering can never go
-- backward or repeat. This index is the belt-and-braces half of that
-- fix: safe now that numbering is monotonic, since no two rows (live or
-- voided) for the same `prescribed_set_id` can ever legitimately share a
-- `set_no` once it is assigned this way.
CREATE UNIQUE INDEX ux_logged_set_prescribed_set_no
    ON logged_set (prescribed_set_id, set_no);

-- ## H3 -- `program.active` gets a Version side-table, mirroring
-- `habit_schedule_version` (0003) / `allowance_bound_version` (0004) /
-- `task_due_date_version` (0017)
--
-- Ticket 109's own Completeness formula ("Session never opened, Program
-- active" -> grades 0; not active -> grades 1) reads whether a Program
-- was active ON THE DAY a gym Habit's period closed. LVTM-0024's test --
-- "does the closed-period fold `mark(day) = satisfied/required` read
-- this field?" -- therefore reaches `program.active` exactly the way it
-- already reaches `Habit.state`, `Allowance.active` and `Task.due_date`,
-- even though no fold in THIS phase (107b) reads it yet. A plain mutable
-- column is exactly the failure CLAUDE.md names for all three of those:
-- it "doesn't price anything, it decides whether a period was due at
-- all -- so a mutable one erases history rather than re-pricing it."
-- Concretely: run a Program Jan-Mar, flip `active = 0` in April, and
-- every un-Sessioned gym day back in Jan-Mar would retroactively flip
-- Completeness 0 -> 1 the instant 109 ships -- past Forgone XP vanishing
-- and past heatmap Marks brightening, with no edit to any of those past
-- days at all.
--
-- `program.active` STAYS a plain column on `program` -- deliberately,
-- mirroring `item.due_date` staying next to `task_due_date_version`
-- (see `core/task_due_dates.py`'s docstring for the identical rationale)
-- -- so a cheap live read ("is this Program active right now") never has
-- to run `resolve_as_of` against today's date. But from this migration
-- forward it is written ONLY by `core/training/programs.py`'s version-table
-- helpers, kept in lockstep purely as a denormalized convenience, and it
-- is NEVER the source of truth for a closed-period fold: 109's
-- Completeness (and anything else LVTM-0024 ever reaches here) MUST
-- resolve through `program_active_version` via `core.versions
-- .resolve_as_of`, called with rows in `ORDER BY effective_from, id` so
-- that a same-day double-Supersede ties toward whichever version was
-- written LAST -- `resolve_as_of`'s own documented (and previously
-- wrong-shipped) tiebreak.
--
-- The very first version for a Program is an ESTABLISHMENT (the
-- Program's own creation date), not a Supersede -- it does not go
-- through `next_day_boundary`, exactly like a Habit's first schedule
-- version landing on its own `start_date`. Every later edit through
-- `core.training.programs.supersede_active` lands at `next_day_boundary(today)`,
-- never today itself -- flipping a Program inactive at 3pm must not
-- retroactively change how today itself already graded.
CREATE TABLE program_active_version (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    program_id     INTEGER NOT NULL REFERENCES program(id),
    active         INTEGER NOT NULL CHECK (active IN (0, 1)),
    effective_from TEXT NOT NULL
);

CREATE INDEX ix_program_active_version_program_id ON program_active_version (program_id);

-- Backfill: every Program that already exists as of this migration gets
-- its current `active` value recorded as its first (establishing)
-- version, effective from its own creation date -- there is no earlier
-- date a fold could ever legally ask about. The live DB has zero Program
-- rows as of this migration (0030 shipped with no dogfooding data yet
-- against these tables -- verified directly), so this is a no-op there;
-- it only matters for a database that picks this migration up later
-- with real rows already present. Mirrors 0017's own
-- `task_due_date_version` backfill (`MIN(date(created_at), due_date)`)
-- in shape, minus the `due_date` half since `active` has no analogous
-- second date to floor against.
INSERT INTO program_active_version (program_id, active, effective_from)
    SELECT id, active, date(created_at) FROM program;

-- ## M11 (decision, no schema change here) -- `session.occurred_on` and
-- `program.habit_id` stay plain mutable columns.
--
-- Nothing in 107b's core layer can change either one today (verified
-- directly: no edit_session/re-date function exists), so both are safe
-- for now. But 109's `mark(day)` will read `session.occurred_on` to
-- decide which day a Session grades, which puts it on the LVTM-0024 list
-- the moment that fold exists. Re-dating a finished Session at that
-- point is a Correction (LVTM-0025), and building that affordance is
-- explicitly ticket 109's job -- 107c/107d must NOT add a casual
-- "edit occurred_on" endpoint before then.
--
-- ## L5/L6 (decision, no schema change here)
--
-- Multiple stale OPEN Sessions can exist across different days for the
-- same Program -- only ONE open Session per Program PER DAY is enforced
-- (`ux_session_one_open_per_program_day`, 0030). And nothing stops
-- several Programs from being `active = 1` at once -- there is no
-- one-active-Program-at-a-time constraint. Both are left exactly as-is
-- by this fix pass; 107d (session UI/cleanup) and 109 (grading) are
-- where these get resolved, not here.
