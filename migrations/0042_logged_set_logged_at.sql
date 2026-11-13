-- 0042_logged_set_logged_at.sql
--
-- Ticket 149: a set can be added to a finished Session (an LVTM-0025
-- Backfill), and the record must say it was.
--
-- `logged_at` is an event record: the instant the row was written, in the same
-- form as `session.finished_at` (`%Y-%m-%dT%H:%M:%fZ`, UTC). "Added after
-- finishing" is then a fold, `logged_at > session.finished_at`, never a stored
-- flag. It is a UTC *instant*, not a calendar date, so the Pacific-day rule
-- (LVTM-0008) does not apply to it.
--
-- Existing rows stay NULL. Nobody recorded when they were written, and a NULL
-- reads as "unknown", never as "before finishing". There is no backfill of
-- this column from `session.opened_at` or anything else: that would invent
-- the answer.
--
-- Deliberately a bare ADD COLUMN: ticket 151 rebuilds `logged_set` after this
-- and must carry `logged_at` across.

ALTER TABLE logged_set ADD COLUMN logged_at TEXT;
