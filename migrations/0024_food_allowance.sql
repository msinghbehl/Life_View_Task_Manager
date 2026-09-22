-- 0024_food_allowance.sql
--
-- Fixes a reproduced, intermittent correctness bug with two faces that
-- share one cause (ticket 97).
--
-- A food row has always carried nutrition and nothing else, so whether a
-- food ALSO counts against a COUNT Allowance ("no more than 3 coffee a
-- day") was decided by the classifier, per message, with nothing
-- anchoring it. Measured over four trials each against the live DB:
--
--     "5 egg whites"              -> invented ENTRY 5 COUNT -> Brushing   2/4
--     "office coffee"             -> omitted  ENTRY 1 COUNT -> Coffee     4/4
--     "had a coffee at the office"-> omitted  ENTRY 1 COUNT -> Coffee     3/4
--
-- Both faces are the same defect. The model was asked to decide, per
-- message, something that is a property of the FOOD -- so it invented
-- links that do not exist (entry #488 drove the Brushing floor to -3 on
-- 2026-09-20) and omitted the one that does.
--
-- This table states the fact once, on the food, where it belongs. After
-- it, "office coffee" writes Coffee 1 every single time and "5 egg
-- whites" cannot write Brushing at all, because the decision is no
-- longer the model's to make. CLAUDE.md's standing rule: a rule stated
-- in a prompt is a request, a rule stated in code is a rule.
--
-- ⚠️ **Deliberately NOT versioned.** LVTM-0024's test is "does
-- mark(day) = satisfied / required read it?" -- it does not. Like
-- `food.calories`, this is read once at WRITE time and the resolved
-- amount is then stored on the Entry, which is the log. Re-linking a
-- food changes what future logs write and rewrites no closed period,
-- exactly as editing a food's calories does not re-price yesterday's
-- dinner. It is a write-time lookup, not a fold input.
--
-- ⚠️ CALORIES and GRAMS are refused at the `core` layer, not here --
-- `write_food_entries` already resolves those two units automatically
-- from every live Allowance, so a link would double-count them. See
-- `core/food_allowances.py`.

CREATE TABLE food_allowance (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    food_id           INTEGER NOT NULL REFERENCES food(id),
    allowance_id      INTEGER NOT NULL REFERENCES allowance(id),
    -- A scaled integer in the Allowance's OWN unit (LVTM-0007), per ONE
    -- portion of the food. Multiplied by the logged quantity at write
    -- time with exact Fraction arithmetic, rounded half-up exactly once.
    units_per_portion INTEGER NOT NULL CHECK (units_per_portion >= 0),
    created_at        TEXT    NOT NULL,
    UNIQUE (food_id, allowance_id)
);

CREATE INDEX idx_food_allowance_food ON food_allowance (food_id);
