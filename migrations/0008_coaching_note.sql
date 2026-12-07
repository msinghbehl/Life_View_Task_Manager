-- 0008_coaching_note.sql
--
-- The coaching note's storage shape only (ticket 26) -- generation and
-- scheduling are phase 9's job. ⚠️ This is the one thing in the whole
-- system stored because it cannot be re-derived (LVTM-0026): its
-- figures are *generated*, not folded, so a repair to the period
-- underneath it cannot simply re-run a fold to fix it.
--
-- Append-only per period, never an UPDATE: a Correction or Backfill
-- touching a period whose note already exists queues a fresh row for
-- the *same* `period_key` rather than overwriting the old one --
-- "latest by created_at is current, and the note you actually read
-- stays readable" (CONTEXT.md "Coaching note"). That is a supersede,
-- not a Correction: the note was honest when written and the period
-- underneath it moved.
--
-- `period_key` is an opaque, caller-defined string identifying which
-- period this note is about (e.g. a `YYYY-MM` month key) -- deliberately
-- not two `TEXT` date columns here: phase 9 owns what a "period" means
-- for coaching-note purposes (monthly, per the ticket's own worked
-- example), and this table only needs to group and order rows by it,
-- never to reason about its internal date range.
--
-- No BEGIN/COMMIT here: the migration runner (core/db.py) wraps this
-- file's statements together with its own schema_version bookkeeping in
-- one atomic transaction, so applying a migration and recording it can
-- never be split by a crash.

CREATE TABLE coaching_note (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    period_key   TEXT NOT NULL,
    body         TEXT NOT NULL,
    created_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX ix_coaching_note_period_key_created_at ON coaching_note (period_key, created_at);
