-- 0048_standing_fact.sql
--
-- A Standing fact (ticket 169; CONTEXT.md "Standing fact"; LVTM-0042):
-- something true about the person that the goal-shaping agent carries
-- between conversations, kept with the quote it came from and the date it
-- was said. Only an approved Change set line adds or retires one;
-- `core/standing_facts.py` owns every read and write.
--
-- `added_by_line_id` is nullable only because the dry run applies lines on
-- an in-memory copy before any `change_set_line` row exists. The live apply
-- always stamps it.
--
-- `change_set_line.reason_fact_id` is the fact a line cites when its
-- `reason_source` is `standing_fact` (0046 already admits that value).
--
-- The migration runner (core/db.py) wraps this file in one atomic
-- transaction with schema_version bookkeeping.
CREATE TABLE standing_fact (
    id                 INTEGER PRIMARY KEY,
    statement          TEXT NOT NULL,
    quote              TEXT NOT NULL,
    said_on            TEXT NOT NULL,
    added_by_line_id   INTEGER REFERENCES change_set_line (id),
    retired_at         TEXT,
    retired_by_line_id INTEGER REFERENCES change_set_line (id)
);

CREATE VIEW standing_fact_live AS
    SELECT * FROM standing_fact WHERE retired_at IS NULL;

ALTER TABLE change_set_line ADD COLUMN reason_fact_id INTEGER REFERENCES standing_fact (id);
