-- 0014_notifications_sent.sql
--
-- Creates `notifications_sent` (03 D8/LVTM-0006; 07 D9's own enum) --
-- the ONE thing the nightly notifier job ever writes (phase 9, ticket
-- 30). Every period outcome, streak, shield, Remaining, Pace and XP
-- figure is folded fresh on every read; this table's only job is
-- "don't double-text me" -- re-running the nightly job is harmless
-- because it mutates nothing else.
--
-- Keyed `(kind, entity_id, period_start)` (03's own sketch). Widened
-- well beyond the three push kinds themselves: 07 D9's own table notes
-- it "holds more than the three push kinds" -- `pace_allowance`/
-- `pace_goal`/`coaching_note` rate-limit *lines inside* a push, and
-- 14 D7 adds `backfill_habit`/`backfill_allowance`/`review`/
-- `overdue_goal` to rate-limit which *questions* get asked. See
-- `notifier_ops/sent.py` for the exact `kind` vocabulary this phase
-- writes.
--
-- ⚠️ NULL-entity handling, decided and documented here rather than left
-- implicit: SQLite's own `UNIQUE` constraint treats every NULL as
-- distinct from every other NULL, so a naive `entity_id INTEGER` left
-- NULL for `checkin`/`last_call`/`coaching_note` (which name no entity)
-- would let the uniqueness constraint silently admit duplicate rows for
-- the exact same day -- two `checkin` rows for the same date would both
-- satisfy `UNIQUE(kind, entity_id, period_start)` because `NULL != NULL`
-- in SQL. Two ways to avoid that: a partial unique index per `kind`
-- (workable, but it means either enumerating every entity-less `kind` in
-- a `WHERE` clause here, needing a migration edit every time
-- `notifier_ops.sent`'s enum grows, or a second, differently-shaped
-- index -- both add a maintenance seam this table does not need), or a
-- **sentinel** value that can never collide with a real entity id. This
-- migration picks the sentinel: `entity_id` is `NOT NULL DEFAULT 0`, and
-- `0` is used for every entity-less `kind`. `0` can never be a genuine
-- entity id anywhere in this schema, because every entity table uses
-- `INTEGER PRIMARY KEY AUTOINCREMENT`, which starts at 1 and never
-- reuses a value (this project's own "always AUTOINCREMENT" rule) -- so
-- the sentinel is structurally safe, not merely conventional, and the
-- table's `UNIQUE` constraint keeps working with zero per-kind
-- exceptions to maintain.
--
-- No BEGIN/COMMIT here: the migration runner (core/db.py) wraps this
-- file's statements together with its own schema_version bookkeeping in
-- one atomic transaction, so applying a migration and recording it can
-- never be split by a crash.

CREATE TABLE notifications_sent (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,

    -- A free TEXT column with no CHECK, deliberately -- mirrors
    -- `motivation_shown.slot`'s own precedent (0012_motivation.sql):
    -- which `kind` values exist is `notifier_ops.sent`'s own enum to
    -- own, and this table must not need a migration every time that
    -- list grows.
    kind          TEXT NOT NULL,

    -- `0` is the entity-less sentinel (see this file's header comment)
    -- for `checkin`/`last_call`/`coaching_note`. Every other `kind`
    -- stores the real Habit/Allowance/Goal/Task id it names.
    entity_id     INTEGER NOT NULL DEFAULT 0,

    -- An opaque, caller-defined ISO date string identifying the period
    -- this send guards -- a calendar date for `checkin`/`last_call`, a
    -- Task's due datetime for `reminder`, a period/week/month start for
    -- `pace_allowance`/`pace_goal`/`coaching_note`, and the closed
    -- period's/review window's/target date's own start for
    -- `backfill_*`/`review`/`overdue_goal` (14 D7). This table has no
    -- opinion on its shape beyond "a string", exactly like
    -- `core.coaching_note.period_key`.
    period_start  TEXT NOT NULL,

    sent_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),

    UNIQUE (kind, entity_id, period_start)
);

-- Speeds up `was_sent`'s point lookup and any future per-kind listing
-- (e.g. "every Check-in ever sent").
CREATE INDEX ix_notifications_sent_kind_period ON notifications_sent (kind, period_start);
