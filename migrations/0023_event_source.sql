-- 0023_event_source.sql
--
-- Which surface wrote each event row (ticket 58).
--
-- Every event row was byte-identical regardless of origin: a
-- `habit_completion` from Telegram, from the web UI, and from
-- `scripts/habits.py` could not be told apart. So capture habits were
-- unanswerable ("am I using voice or always typing?"), and -- the
-- sharper motive -- when a surface writes something *wrong*, as the
-- classifier did in ticket 36, there was no way to select the other
-- rows that surface wrote in order to check them. That is now
-- `WHERE source = 'bot'`.
--
-- ⚠️ NULLABLE, deliberately. Every row written before this migration
-- carries NULL, which is honest: we genuinely do not know where it came
-- from, and inventing a default would assert provenance we never
-- recorded. New rows never carry NULL -- `source` is a *required*
-- keyword-only argument on all five `core` writers, so a new call site
-- fails loudly rather than silently writing NULL.
--
-- ⚠️ Nothing folds over this column. LVTM-0024's test -- "a field is
-- versioned iff `mark(day) = satisfied ÷ required` reads it" -- puts it
-- on the entity row rather than a version side-table, because the fold
-- does not read it. It records who wrote history, never what history
-- says, so it can neither erase nor re-price a closed period.
-- LVTM-0006 is likewise untouched: this is a recorded fact about a
-- write, not a derived number.
--
-- ⚠️ THREE values, not four. An earlier draft of the ticket proposed a
-- `notifier` member; `notifier_ops/` writes no event rows at all, and a
-- CHECK member with zero call sites weakens the constraint it appears
-- to strengthen. Adding one later is another migration, which is the
-- correct cost for widening what may reach storage.
--
-- The five `_live` views over these tables are all `SELECT *`, which
-- SQLite re-expands against the current schema, so they pick the column
-- up with no recreation needed.

ALTER TABLE habit_completion
    ADD COLUMN source TEXT CHECK (source IN ('bot', 'web', 'script'));

ALTER TABLE entry
    ADD COLUMN source TEXT CHECK (source IN ('bot', 'web', 'script'));

ALTER TABLE goal_reading
    ADD COLUMN source TEXT CHECK (source IN ('bot', 'web', 'script'));

ALTER TABLE item
    ADD COLUMN source TEXT CHECK (source IN ('bot', 'web', 'script'));

ALTER TABLE day_freeze
    ADD COLUMN source TEXT CHECK (source IN ('bot', 'web', 'script'));

-- Provenance is always asked as "what did <surface> write", never as
-- "what wrote this row" -- the row is already in hand by then. Indexed
-- on the two tables large enough for a scan to matter.
CREATE INDEX ix_entry_source ON entry (source);
CREATE INDEX ix_item_source ON item (source);
