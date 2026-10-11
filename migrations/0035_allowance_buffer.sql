-- 0035_allowance_buffer.sql
--
-- Ticket 69 (DECIDED): a per-Allowance daily buffer for calories that are
-- systematically never logged -- cooking oil, sauce, cream in coffee, the
-- butter a restaurant finished a dish with. The user's own call was shape
-- C, **counting**: the verdict becomes `logged + buffer <= bound`, not
-- merely a drawn band over an unchanged verdict. Apply LVTM-0024's test:
-- *is the field read by `mark(day) = satisfied / required`?* Yes, through
-- `core.allowance_log.period_outcomes_for`'s own `met` computation -- so
-- this is **not a column on `allowance`**. A plain column would silently
-- rewrite every past day's Mark and XP the first time the buffer is
-- retuned (exactly the mistake 15/LVTM-0024 already exists to rule out).
-- This table is the mirror of `allowance_bound_version`
-- (0004_allowances.sql) and `task_due_date_version` (0017): one row per
-- dated configuration, read **as-of-the-date, never as-of-now**, via the
-- shared `core.versions.resolve_as_of` -- see `core/allowance_buffer.py`.
--
-- A Supersede always lands at the next DAY boundary
-- (`core.versions.next_day_boundary`), never today -- the identical
-- reason `allowance_bound_version` lands there: tightening the buffer at
-- 3pm must not fire a Breach for what was already consumed under the old
-- assumption. Same-`effective_from` ties resolve toward the row supplied
-- LAST, via the shared `resolve_as_of` + every caller's own
-- `ORDER BY effective_from, id` (`core/allowance_buffer.py`).
--
-- ⚠️ Unlike `allowance_bound_version`, an Allowance is NOT guaranteed to
-- ever have a row here. Most Allowances (Protein, Caffeine, Dining Out...)
-- never get a buffer at all, and Calories itself had none until this
-- ticket's own CLI call establishes one. A read with no version in force
-- resolves to buffer 0 (`core.allowance_buffer.resolve_buffer_as_of`),
-- which is also what makes "an Allowance with no buffer version folds
-- exactly as before" true by construction rather than by a special case
-- threaded through every reader.
--
-- ⚠️ Refused outright for a `floor` Allowance, at the `core` write
-- boundary (`core/allowance_buffer.py`'s `establish_buffer`/
-- `supersede_buffer`), never merely left unconfigured: a buffer on a
-- Floor means "credit me protein I did not log", which pays you for not
-- logging -- 09 D8's honest-logging argument, the same one that refuses
-- a negative Entry. SQLite has no FK-aware CHECK to enforce this at the
-- schema level (a CHECK cannot read another table's row), so the guard
-- lives entirely in Python, exactly like `allowance`'s own
-- direction/period refusals in `core/allowances.py`.
--
-- No backfill: the table starts with zero rows for every existing
-- Allowance. The user sets Calories' own buffer explicitly, afterwards,
-- via `scripts/allowances.py buffer` -- never silently defaulted by this
-- migration.
--
-- No BEGIN/COMMIT here: the migration runner (core/db.py) wraps this
-- file's statements together with its own schema_version bookkeeping in
-- one atomic transaction, so applying a migration and recording it can
-- never be split by a crash.

CREATE TABLE allowance_buffer_version (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    allowance_id   INTEGER NOT NULL REFERENCES allowance(id),

    -- A scaled integer (LVTM-0007), same unit as the Allowance's own
    -- bound -- 150 calories is `150`, never a float. Never negative
    -- (enforced in core/allowance_buffer.py): a buffer is a margin added
    -- to what was logged, not a credit subtracted from it.
    buffer         INTEGER NOT NULL,

    -- Read as-of-the-date, never as-of-now (LVTM-0024).
    effective_from TEXT NOT NULL
);

CREATE INDEX ix_allowance_buffer_version_allowance_id ON allowance_buffer_version (allowance_id);
