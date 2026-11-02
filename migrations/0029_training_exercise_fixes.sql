-- 0029_training_exercise_fixes.sql
--
-- Two fixes to 0028's schema, found by validator review after 0028 had
-- already been applied to the live `lifeview.db` (a launchd restart
-- auto-migrated from the then-uncommitted file; `schema_version` = 28,
-- applied 2026-09-30T03:22:43Z). `run_migrations` never re-applies a
-- recorded version, so an edit to 0028 itself would simply never reach
-- the live database and would silently diverge from what's checked in --
-- every schema change from here on is its own new numbered migration,
-- this one included.
--
-- 1. `ix_exercise_slug` is dead and is dropped. `exercise.slug` is
--    declared `UNIQUE`, which SQLite already backs with its own
--    `sqlite_autoindex_exercise_1` -- confirmed with
--    `EXPLAIN QUERY PLAN SELECT * FROM exercise WHERE slug = ?`, which
--    reports `SEARCH exercise USING INDEX sqlite_autoindex_exercise_1
--    (slug=?)`, never `ix_exercise_slug`. The redundant index was a
--    mis-mirror of `0021_food`'s `ix_food_name`, where `food.name` is
--    *not* UNIQUE and that index is the only thing making a name lookup
--    an index search instead of a table scan -- exercise's `slug` needed
--    no such help.
--
-- 2. `ux_exercise_muscle_one_role` makes LVTM-0035's "primary wins"
--    invariant structurally impossible to violate, rather than merely
--    fixed in `core/training/exercises_import.py`. Before this migration, a
--    muscle listed as both `primaryMuscles` and `secondaryMuscles` for
--    one exercise (3 of the 584 strength rows in the vendored dataset:
--    `Barbell_Step_Ups`/quadriceps, `Bent-Arm_Barbell_Pullover`/lats,
--    `Clean_and_Press`/shoulders) could be stored as *two*
--    `exercise_muscle` rows, one per role -- and LVTM-0035 weights
--    primary 1.0 and secondary 0.5, so that pair silently inflates a
--    coverage fold to 1.5 sets per logged set. The importer now drops
--    the secondary entry when the muscle is already primary (see
--    `core/training/exercises_import.py::_normalize_muscles`), and this unique
--    index means a future writer that skips that dedup fails the import
--    loudly instead of quietly double-counting.

DROP INDEX ix_exercise_slug;

CREATE UNIQUE INDEX ux_exercise_muscle_one_role
    ON exercise_muscle (exercise_id, muscle);
