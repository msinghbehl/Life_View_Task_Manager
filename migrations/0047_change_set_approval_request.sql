-- 0047_change_set_approval_request.sql
--
-- The web review screen's "Approve in Telegram" (ticket 167; LVTM-0042).
-- Approval has no HTTP route: the screen records a request here, the bot's
-- poll loop drains unsent rows into a Telegram message with ✅/✗ buttons,
-- and only that ✅ approves. The same web-to-bot queue shape as
-- `coaching_note_regen_queue` (0016).
--
-- `fingerprint` is a SHA-256 of the selected lines' positions and shown
-- impacts at the moment of the request (`core.change_sets.requests`). A ✅
-- approves only while the set still matches it, so a deselect or a moved
-- impact after sending makes the button refuse instead of approving
-- something the screen never showed.
--
-- A row is a work item, not a domain fact: `sent_at` and `answered_at` are
-- set in place.
--
-- The migration runner (core/db.py) wraps this file in one atomic
-- transaction with schema_version bookkeeping.
CREATE TABLE change_set_approval_request (
    id            INTEGER PRIMARY KEY,
    change_set_id INTEGER NOT NULL REFERENCES change_set (id),
    fingerprint   TEXT NOT NULL,
    requested_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    sent_at       TEXT,
    answered_at   TEXT
);

CREATE INDEX ix_change_set_approval_request_sent_at ON change_set_approval_request (sent_at);
