-- 0021_food.sql
--
-- Creates the food reference table (ticket 34). Food is reference data,
-- consulted at Entry-write time to resolve human-readable food names and
-- quantities into calorie/protein amounts, then stored as scaled integers
-- on the Entry itself (D1 — LVTM-0024 test: `mark(day)` does not read the
-- food table, it reads Entry amounts). The Entry stores the resolved
-- amount, never a food_id that would dereference later, so correcting a
-- food row leaves existing Entries untouched.
--
-- Aliases: comma-separated lowercase names (the way habit schedules use
-- weekdays). Match on name or any alias, case-insensitive, at capture time.
-- A user types "eggs" or "EGG" or a stored alias like "ON protein" — all
-- resolve the same way (core/food.py::lookup_by_name_or_alias).
--
-- Per-unit stored values at higher precision than the Entry's unit (D3):
-- - calories: whole calories (no decimals)
-- - protein_mg: milligrams (not grams), so rounding happens once, at the
--   end, after multiplying by quantity using Fraction (core/food.py).
--
-- The migration runner (core/db.py) wraps this file's statements in one
-- atomic transaction with schema_version bookkeeping, so applying this
-- migration and recording it can never be split by a crash.

CREATE TABLE food (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT NOT NULL,
    portion        TEXT NOT NULL,
    calories       INTEGER NOT NULL,
    protein_mg     INTEGER NOT NULL,
    aliases        TEXT,
    deleted_at     TEXT
);

CREATE VIEW food_live AS
    SELECT * FROM food WHERE deleted_at IS NULL;

CREATE INDEX ix_food_name ON food (name);
