-- 0012_motivation.sql
--
-- Creates the Motivation library (phase 8, ticket 29; 07 D4's settled
-- schema, plus 18 D4's Telegram-bridge addition) -- the capture side
-- only. Curation (retire/edit/re-tag) is a web-only concern (LVTM-0009);
-- this migration exists so the bot has somewhere to write a captured
-- quote or clip.
--
-- Schema is 07 D4's own sketch, widened by two columns beyond it:
-- 18 D4's `telegram_message_link` (the "Telegram bridge" affordance),
-- and this migration's own `clip_type`. Neither 07 D4 nor 18 D4 names
-- `clip_type`, so it is flagged here rather than claimed as verbatim --
-- it exists because re-sending a stored `file_id` needs to know which
-- Bot API method applies (`sendVideo`/`sendVoice`/`sendPhoto`), which
-- neither ADR's sketch had a reason to anticipate.
--
--   motivation       { id, kind: quote|clip, body|file_id, caption?,
--                      area_id?, clip_type?, telegram_message_link?,
--                      added_at, retired_at? }
--   motivation_shown { id, motivation_id, slot, shown_at }
--
-- `body`/`file_id` are two separate nullable columns rather than one
-- polymorphic column, mirroring how this schema always splits a
-- kind-dependent field (see allowance's own weekdays/n_per_week split in
-- 0003_habits.sql) -- a CHECK below enforces exactly one is populated
-- per `kind`.
--
-- Never hard-deleted (LVTM-0002) -- `retire_motivation` sets
-- `retired_at` in place. `motivation_shown` is its own append-only log,
-- never a stored `seen` flag on `motivation` itself (LVTM-0006) --
-- "shown recently" is folded from this table on every read.
--
-- No BEGIN/COMMIT here: the migration runner (core/db.py) wraps this
-- file's statements together with its own schema_version bookkeeping in
-- one atomic transaction, so applying a migration and recording it can
-- never be split by a crash.

CREATE TABLE motivation (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,

    kind                    TEXT NOT NULL CHECK (kind IN ('quote', 'clip')),

    -- A quote's text. NULL for a clip.
    body                    TEXT,

    -- A clip's Telegram `file_id` -- the bot re-sends by this id forever
    -- without re-uploading (07 D4), so no video ever touches this VPS's
    -- disk. NULL for a quote.
    file_id                 TEXT,

    -- What kind of media the `file_id` names -- needed to re-send it
    -- with the right Telegram API method (`sendVideo`/`sendVoice`/
    -- `sendPhoto`). NULL for a quote.
    clip_type               TEXT CHECK (clip_type IN ('video', 'voice', 'photo')),

    -- Optional on either kind.
    caption                 TEXT,

    -- Optional Area tag (07 D4): selection prefers a match, falls back
    -- to the untagged pool -- a five-item library still works on day
    -- one. NULL means untagged.
    area_id                 INTEGER REFERENCES area(id),

    -- 18 D4's addition beyond 07 D4's original shape: the chat/message
    -- link alongside the `file_id`/quote, so a curation screen that
    -- cannot preview a clip locally has an "Open in Telegram" hand-off
    -- with somewhere to point. Optional -- always set by the bot's own
    -- capture path, but left nullable so a future non-Telegram source
    -- (never built) would not need a schema change.
    telegram_message_link   TEXT,

    added_at                TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    retired_at               TEXT,

    CHECK (
        (kind = 'quote' AND body IS NOT NULL AND file_id IS NULL AND clip_type IS NULL)
        OR
        (kind = 'clip' AND file_id IS NOT NULL AND body IS NULL AND clip_type IS NOT NULL)
    )
);

CREATE VIEW motivation_live AS
    SELECT * FROM motivation WHERE retired_at IS NULL;

CREATE INDEX ix_motivation_area_id ON motivation (area_id);

-- Append-only "shown" log (07 D4) -- rotation is a fold over this table
-- (`times_shown`, `last_shown_on`), never a stored `seen` column on
-- `motivation` itself (LVTM-0006). `slot` is left a free TEXT column
-- with no CHECK here deliberately: which push slots exist
-- (`Check-in`/`Last Call`, 07 D5) is phase 9's own enum to own, and this
-- table must not need a migration every time that list changes.
CREATE TABLE motivation_shown (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    motivation_id   INTEGER NOT NULL REFERENCES motivation(id),
    slot            TEXT NOT NULL,
    shown_at        TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX ix_motivation_shown_motivation_id ON motivation_shown (motivation_id);
