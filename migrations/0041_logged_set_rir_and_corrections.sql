-- 0041_logged_set_rir_and_corrections.sql
--
-- Ticket 140: effort is recorded per set, and a logged set can be corrected.
--
-- ## `rir` moves from the exercise to the set
--
-- `session_rir` (0030) is unique per `prescribed_set`, so a second set's
-- answer overwrote the first's. The answer belongs to the set it describes:
-- 0 = failed, 1 = 1-2 left, 3 = 3+ left, or NULL when nobody said. It is
-- recorded self-report, never folded into a score, so NULL costs nothing.
--
-- There is NO backfill from `session_rir`. Copying one per-exercise answer
-- onto each of its sets would invent per-set data nobody gave. `session_rir`
-- stays as a read-only legacy table; progression falls back to it only when
-- no live set of that exercise carries an effort of its own.
--
-- ## A correction is a new row beside a voided one
--
-- A Correction (LVTM-0025) voids the wrong row and inserts its replacement,
-- so the mistake stays visible (LVTM-0002). `replaces_id` names the row it
-- supersedes. The replacement keeps the original's `set_no`, which the old
-- unique index (0031) forbade, so that index becomes partial: unique among
-- LIVE rows only. `log_set` still numbers new sets MAX(set_no) + 1 over every
-- row, voided included, so numbering stays monotonic.
--
-- The migration runner (core/db.py) wraps this file in one atomic
-- transaction with schema_version bookkeeping.

ALTER TABLE logged_set ADD COLUMN rir INTEGER CHECK (rir IN (0, 1, 3));
ALTER TABLE logged_set ADD COLUMN replaces_id INTEGER REFERENCES logged_set(id);

DROP INDEX ux_logged_set_prescribed_set_no;
CREATE UNIQUE INDEX ux_logged_set_prescribed_set_no
    ON logged_set (prescribed_set_id, set_no)
    WHERE voided_at IS NULL;
