-- 0011_unclassified.sql
--
-- Creates the `unclassified` table (phase 8, ticket 29; CONTEXT.md
-- "Unclassified") -- raw captured text held after the classifier failed
-- twice (the model was unreachable, or returned garbage, on both
-- attempts). Deliberately its own state, never an Item: it is not yet
-- known *what* the message is, so filing it as a Note would assert
-- something untrue.
--
-- Never hard-deleted (LVTM-0002) -- a row is "resolved" in place
-- (`resolved_at` + `resolved_via`), either because a Retry succeeded or
-- because the user chose to sort it manually and dismiss the raw row
-- (18 D1's "Sort manually" affordance). The live queue (`/inbox`,
-- Today's inbox row) is every row with `resolved_at IS NULL`.
--
-- No BEGIN/COMMIT here: the migration runner (core/db.py) wraps this
-- file's statements together with its own schema_version bookkeeping in
-- one atomic transaction, so applying a migration and recording it can
-- never be split by a crash.

CREATE TABLE unclassified (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,

    -- The exact text the user sent, unmodified -- Retry re-runs the
    -- classifier against this same string.
    raw_text        TEXT NOT NULL,

    -- Free text: "model unreachable" / "invalid JSON" / the last parse
    -- error's message. Purely diagnostic; nothing here reads it as an
    -- enum.
    failure_reason  TEXT,

    created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),

    -- Set together, exactly once, whichever comes first: a successful
    -- Retry (`resolved_via = 'retried'`) or a manual dismiss
    -- (`resolved_via = 'sorted_manually'`). NULL/NULL means still live.
    resolved_at     TEXT,
    resolved_via    TEXT CHECK (resolved_via IN ('retried', 'sorted_manually')),

    CHECK ((resolved_at IS NULL) = (resolved_via IS NULL))
);

-- Above Unsorted on Today's inbox row and in /inbox (04 D8): a held row
-- might be an Entry making a gauge under-count, or a Completion whose
-- streak breaks at midnight -- oldest-first is the queue-drain order.
CREATE INDEX ix_unclassified_live ON unclassified (created_at) WHERE resolved_at IS NULL;
