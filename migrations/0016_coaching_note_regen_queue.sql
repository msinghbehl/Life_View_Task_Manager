-- 0016_coaching_note_regen_queue.sql
--
-- A small, deliberately dumb work queue (phase 9, ticket 30) -- the
-- mechanism behind CONTEXT.md's "a repaired month queues a regeneration
-- on the bot's async loop (the receipt still lands immediately) and the
-- new note appends."
--
-- ⚠️ `bot.py`'s long-poll loop (phase 8) is synchronous, not literally
-- async -- there is no task queue, no worker process, and this phase is
-- not the place to build one (CLAUDE.md: "keep dependencies minimal --
-- no over-engineering"). This table is the pragmatic reading of "queue a
-- regeneration": a Correction/Backfill that lands after a coaching note
-- already exists for its month appends one row here; `run_forever`'s own
-- periodic tick (see `notifier_ops/coaching.py::process_due_regenerations`)
-- drains unprocessed rows and calls the real generator, so the write that
-- triggered the repair never blocks on an LLM call and its own receipt
-- lands immediately, unaffected.
--
-- ⚠️ **Known, flagged gap**: no Correction/Backfill code path in this
-- codebase actually calls `notifier_ops.coaching.queue_regeneration` yet
-- -- every call site that would (`core.habits.correct_schedule`,
-- `core.allowances.correct_bound`, `core.habit_log.void_completion`/
-- `void_pause`, `core.allowance_log.void_pause`, `core.entries.void_entry`)
-- lives in a phase 1-8 file this phase was told not to modify. The queue,
-- its drain function and its idempotent "don't regenerate twice for
-- rows already processed" behaviour are built and fully tested here;
-- wiring the one-line `queue_regeneration(...)` call into each of those
-- five existing write paths is the remaining integration step, flagged
-- in this phase's own report rather than done silently.
--
-- Plain, not append-only in the usual sense of this schema: a row here
-- is a work item, not a domain fact, so `processed_at` is set in place
-- once drained rather than the row being superseded. Never read by any
-- fold -- LVTM-0006 has nothing to say about a to-do list.
--
-- No BEGIN/COMMIT here: the migration runner (core/db.py) wraps this
-- file's statements together with its own schema_version bookkeeping in
-- one atomic transaction, so applying a migration and recording it can
-- never be split by a crash.

CREATE TABLE coaching_note_regen_queue (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    period_key    TEXT NOT NULL,
    requested_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    processed_at  TEXT
);

-- Speeds up "every still-pending regeneration" -- the drain query.
CREATE INDEX ix_coaching_note_regen_queue_pending
    ON coaching_note_regen_queue (period_key)
    WHERE processed_at IS NULL;
