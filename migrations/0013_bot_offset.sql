-- 0013_bot_offset.sql
--
-- Creates `bot_offset`, a single-row table holding the last Telegram
-- `update_id` this process has finished handling (phase 8, ticket 29
-- review fix). `bot.py`'s long-poll loop previously kept this purely as
-- an in-memory local variable, defaulting to `None` on every process
-- start -- so a crash, a `systemd` restart, or a VPS reboot between
-- finishing an update and making the *next* `getUpdates` call (the only
-- thing that tells Telegram's servers "you may stop redelivering
-- everything up to here") replayed every update since the last
-- successful `getUpdates` call. New-row operations (Item/Entry/
-- Completion/Reading) write unconditionally with no confirmation step,
-- so a replayed "gym done, $12 on lunch" silently doubled a Completion
-- and an Entry -- exactly the "gauge must never be silently wrong"
-- failure this whole phase exists to prevent, reintroduced one layer up
-- in the delivery loop rather than the classifier.
--
-- One row, one column, updated after every update this process finishes
-- handling (success or a caught failure -- see `bot.py`'s per-update
-- exception isolation, this same review fix). No BEGIN/COMMIT here: the
-- migration runner (core/db.py) wraps this file's statements together
-- with its own schema_version bookkeeping in one atomic transaction.

CREATE TABLE bot_offset (
    id           INTEGER PRIMARY KEY CHECK (id = 1),
    last_offset  INTEGER
);

INSERT INTO bot_offset (id, last_offset) VALUES (1, NULL);
