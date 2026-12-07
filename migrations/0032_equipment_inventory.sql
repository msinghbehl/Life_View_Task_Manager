-- 0032_equipment_inventory.sql
--
-- Ticket 112a: which equipment classes are available to train with right
-- now. A flat flag table, one row per equipment class already
-- CHECK-constrained on `exercise.equipment` (migration
-- `0028_training_exercise.sql`) -- the same 12 strings, no new enum to
-- keep in sync by hand (`core/training/equipment.py` imports `core.training.exercises
-- .EQUIPMENT` rather than redeclaring the list).
--
-- ## Not versioned -- LVTM-0024's test, applied
--
-- The test is "does `mark(day) = satisfied / required` read this field?"
-- Nothing does: there is no closed-period fold anywhere in this schema
-- that reads equipment availability at all -- it is consulted live, by
-- 110's suggestion ("re-suggest this Slot from what's available") and by
-- the Program form, both of which ask "what can I use *right now*", never
-- "what could I use as of some past date". A Session already freezes its
-- own `prescribed_set` rows at open time (migration `0030`'s header) and
-- never re-reads the Program, let alone the equipment inventory --
-- marking `barbell` unavailable today cannot retroactively change which
-- exercise a closed Session's history names (ticket 112's own test 7).
-- So this table is a plain mutable flag table, matching `program.active`
-- *before* migration `0031` promoted it to a Version table for the
-- opposite reason (109's Completeness fold reads `active` as-of-a-date).
-- If a later ticket ever adds a fold that reads equipment availability
-- as-of-a-date, that is the moment to add a version side-table here --
-- not before.
--
-- ## No soft-delete
--
-- Every row is seeded once, below, for all 12 fixed equipment classes --
-- never created or retired at runtime, only toggled. `deleted_at`
-- exists on this codebase's reference/event tables to let a row stop
-- being live while past rows that named it stay intact (LVTM-0002); nothing
-- ever references `equipment_inventory` by foreign key (a Slot/
-- prescribed_set names an `exercise_id` directly, never an equipment
-- row), so there is no past row a soft-delete would need to protect.
-- Toggling `available` is an ordinary in-place flag flip, exactly
-- `habit_pause.reason`'s or `session_rir.rir`'s "recorded, overwritten in
-- place, never folded" treatment -- see `core/training/equipment.py`.
--
-- ## Seeded default: a typical apartment gym
--
-- `dumbbell`, `machine`, `cable`, `body only`, `other` and `kettlebells`
-- start available; `barbell`, `bands`, `e-z curl bar`, `exercise ball`,
-- `foam roll` and `medicine ball` start OFF. Apartment gyms frequently
-- have no squat rack, which is why the seeded starting Program (ticket
-- 112's `core/training/program_seed.py`) opens Card A with a goblet squat rather
-- than a back squat -- ticket 112's own stated rationale.
--
-- The migration runner (core/db.py) wraps this file's statements in one
-- atomic transaction with schema_version bookkeeping, so applying this
-- migration and recording it can never be split by a crash.

CREATE TABLE equipment_inventory (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    equipment  TEXT NOT NULL UNIQUE
                   CHECK (
                       equipment IN (
                           'bands', 'barbell', 'body only', 'cable', 'dumbbell',
                           'e-z curl bar', 'exercise ball', 'foam roll',
                           'kettlebells', 'machine', 'medicine ball', 'other'
                       )
                   ),
    available  INTEGER NOT NULL DEFAULT 0 CHECK (available IN (0, 1))
);

INSERT INTO equipment_inventory (equipment, available) VALUES
    ('dumbbell',      1),
    ('machine',       1),
    ('cable',         1),
    ('body only',     1),
    ('other',         1),
    ('kettlebells',   1),
    ('barbell',       0),
    ('bands',         0),
    ('e-z curl bar',  0),
    ('exercise ball', 0),
    ('foam roll',     0),
    ('medicine ball', 0);
