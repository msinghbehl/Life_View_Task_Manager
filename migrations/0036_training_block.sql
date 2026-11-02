-- 0036_training_block.sql
--
-- Ticket 113 -- the Block boundary a block review fires against
-- (LVTM-0033). A Block is the window the coach reviews: it begins when
-- the previous one closes (or, for the very first Block, the first time
-- anything asks about this Program's cadence at all) and ends at
-- whichever comes first of two published-practice triggers -- six
-- elapsed weeks, or `core.training.progression.deload_candidate` firing for this
-- Program. Neither is a tuned threshold dressed as one; see
-- `core/training/block.py`'s own docstring and
-- `docs/adr/0033-progression-is-a-fold-not-a-coach.md`.
--
-- ⚠️ Carries no verdict, and nothing a closed-period fold reads
-- (LVTM-0024's test -- "does `mark(day) = satisfied / required` read
-- this?" -- is negative here: no fold in `core.training.progression`/
-- `core.training.coverage`/anywhere else ever consults a Block's own boundaries).
-- So this is a plain mutable row, not a versioned one -- `ended_on` is
-- written in place by `core.training.block.close_block_and_open_next`,
-- never superseded, because a closed Block has exactly one true closing
-- date and nothing ever needs to ask "what did this Block's boundary
-- look like as of some earlier date".
--
-- The migration runner (core/db.py) wraps this file's statements in one
-- atomic transaction with schema_version bookkeeping, so applying this
-- migration and recording it can never be split by a crash. No
-- BEGIN/COMMIT here for that reason.

CREATE TABLE training_block (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    program_id     INTEGER NOT NULL REFERENCES program(id),

    -- The day this Block was first observed to be open -- see
    -- `core/training/block.py::current_block_for` for why this is
    -- deliberately "first asked about", never the Program's own
    -- `created_at` (which is a wall-clock default and would make the
    -- very first Block's start nondeterministic from any caller that
    -- supplies its own `today`, exactly the trap LVTM-0008 exists to
    -- rule out elsewhere).
    started_on     TEXT NOT NULL,

    -- NULL while this Block is still open. At most one open Block per
    -- Program -- see the partial unique index below.
    ended_on       TEXT
);

CREATE INDEX ix_training_block_program_id ON training_block (program_id);

-- At most one OPEN Block per Program, the same partial-unique-index
-- shape `ux_session_one_open_per_program_day` (0030) and
-- `ux_area_unsorted_singleton` (0001) already establish in this repo.
CREATE UNIQUE INDEX ux_training_block_one_open_per_program
    ON training_block (program_id)
    WHERE ended_on IS NULL;
