-- 0038_exercise_unavailable.sql
--
-- Ticket 123: individual exercises the user has found are NOT available at
-- their gym. `equipment_inventory` (0032) is per equipment CLASS; a gym can
-- have machines but no lying leg curl, and marking `machine` unavailable
-- writes off 10 of 27 Slots at once. This is the finer grain: one row per
-- exercise flagged, read back as a list so a human can decide what to swap.
--
-- ## Not versioned -- LVTM-0024's test, applied
--
-- "Does `mark(day) = satisfied / required` read this?" No. No closed-period
-- fold reads this table. It is a live planning aid, consulted only by the
-- list the user reads back; a Session freezes its own `prescribed_set` rows
-- at open time (0030) and never re-reads it. Flagging an exercise today
-- cannot change what a closed or open Session says. So a plain mutable
-- table is correct, exactly as for `equipment_inventory`. If a later ticket
-- adds a fold that reads availability as-of-a-date, add a version side-table
-- then, not before.
--
-- ## Hard delete, deliberately (an exception to "never hard-delete")
--
-- Un-flagging deletes the row. LVTM-0002's soft-delete protects past rows
-- that reference an id; nothing references `exercise_unavailable` by
-- foreign key, and no history is derived from it. The row is a toggle that
-- happens to carry a date and note, like `equipment_inventory.available`.
--
-- `exercise_id` is UNIQUE: marking twice cannot duplicate a row.
--
-- The migration runner (core/db.py) wraps this file in one atomic
-- transaction with schema_version bookkeeping.

CREATE TABLE exercise_unavailable (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    exercise_id  INTEGER NOT NULL UNIQUE REFERENCES exercise(id),
    noted_on     TEXT NOT NULL,
    note         TEXT
);
