-- 0028_training_exercise.sql
--
-- Creates the Exercise reference library (ticket 107, "The Exercise
-- library" section only -- program/card/slot/session/set tables are later
-- phases, deliberately not created here). Exercise is reference data,
-- seeded once from the vendored `data/exercises.json`
-- (yuhonas/free-exercise-db, Unlicense, see data/README.md) and consulted
-- later when a Slot or a prescribed_set names one -- mirroring 0021_food's
-- shape: a lookup table with its own `_live` view, never joined through at
-- fold time for anything the economy or the heatmap reads.
--
-- Only `category == 'strength'` rows are imported (584 of the dataset's
-- 876). The remaining 292 are stretching, plyometrics, powerlifting,
-- olympic weightlifting, strongman and cardio -- LVTM-0035 keeps every one
-- of them away from a Slot, since a solver (never built) reaching for a
-- strongman or olympic-lift row would hand a beginner's third gym session
-- an exercise nobody selected. `category` itself is not stored -- once the
-- import boundary has filtered on it, nothing downstream needs to ask
-- again, and there is no requirement to round-trip non-strength rows.
--
-- `force`, `mechanic` and `equipment` are all NULLABLE, and each CHECK
-- explicitly permits NULL (`col IS NULL OR col IN (...)`). This is
-- load-bearing, not an oversight: verified directly against the vendored
-- data/exercises.json, of the 584 strength rows --
--   8 have no `force`       (e.g. "Balance_Board", "Band_Assisted_Pull-Up")
--   6 have no `equipment`   (e.g. "Bodyweight_Walking_Lunge", "Decline_Push-Up")
--   4 have no `mechanic`    (e.g. "Double_Kettlebell_Windmill", "Kettlebell_Figure_8")
-- A NOT NULL on any of the three would make the importer either fabricate
-- a value (writing something the dataset never claimed) or silently drop
-- the row -- both wrong for a reference table whose whole job is to
-- reflect the source faithfully. `level`, by contrast, is NOT NULL: all
-- 584 strength rows carry one of beginner/intermediate/expert.
--
-- `cues_json` stores the dataset's `instructions` array (4 of 584 strength
-- rows carry an empty list -- also allowed, as `'[]'`, never NULL, so
-- every row's JSON parses uniformly). `images_json` stores `images`
-- (relative filenames; 3 of 584 are empty). Neither is normalized into
-- its own table -- both are read-only, ordered, and only ever rendered as
-- a whole for one exercise (ticket 111 serves the actual image bytes from
-- upstream raw URLs by relative path; not fetched or stored here).
-- `demo_url` has no source in the dataset today and is left NULL for
-- every seeded row; it exists for a future manually-curated video link.
--
-- The 17-value `muscle` enum and the 12-value `equipment` enum are pinned
-- to the values actually present in the vendored dataset (verified by
-- direct enumeration, not copied from the ticket prose, which quotes 13
-- equipment classes where the vendored file's 876 rows -- strength and
-- non-strength alike -- contain exactly 12 distinct non-null equipment
-- strings; see the migration's own test coverage). `force`
-- (push/pull/static) and `mechanic` (compound/isolation) are the
-- dataset's own two-and-three-value fields. An off-list value must fail
-- the import at the `core.training.exercises` boundary before any row reaches this
-- table -- these CHECKs are the last line of defense, not the validator.
--
-- exercise_muscle is a many-to-many join, because a single exercise
-- commonly trains several muscles at different roles (e.g. "Ab_Roller"
-- is primary=abdominals, secondary=shoulders) -- LVTM-0035's coverage fold
-- reads `role` to weight a set 1.0 (primary) or 0.5 (secondary), so the
-- role must be per-(exercise, muscle), not a single column on `exercise`.
--
-- The migration runner (core/db.py) wraps this file's statements in one
-- atomic transaction with schema_version bookkeeping, so applying this
-- migration and recording it can never be split by a crash.

CREATE TABLE exercise (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    slug           TEXT NOT NULL UNIQUE,
    name           TEXT NOT NULL,
    force          TEXT
                       CHECK (force IS NULL OR force IN ('push', 'pull', 'static')),
    mechanic       TEXT
                       CHECK (mechanic IS NULL OR mechanic IN ('compound', 'isolation')),
    equipment      TEXT
                       CHECK (
                           equipment IS NULL OR equipment IN (
                               'bands', 'barbell', 'body only', 'cable', 'dumbbell',
                               'e-z curl bar', 'exercise ball', 'foam roll',
                               'kettlebells', 'machine', 'medicine ball', 'other'
                           )
                       ),
    level          TEXT NOT NULL
                       CHECK (level IN ('beginner', 'intermediate', 'expert')),
    cues_json      TEXT NOT NULL,
    images_json    TEXT NOT NULL,
    demo_url       TEXT,
    deleted_at     TEXT
);

CREATE TABLE exercise_muscle (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    exercise_id    INTEGER NOT NULL REFERENCES exercise(id),
    muscle         TEXT NOT NULL
                       CHECK (muscle IN (
                           'abdominals', 'abductors', 'adductors', 'biceps', 'calves',
                           'chest', 'forearms', 'glutes', 'hamstrings', 'lats',
                           'lower back', 'middle back', 'neck', 'quadriceps',
                           'shoulders', 'traps', 'triceps'
                       )),
    role           TEXT NOT NULL CHECK (role IN ('primary', 'secondary'))
);

CREATE VIEW exercise_live AS
    SELECT * FROM exercise WHERE deleted_at IS NULL;

CREATE INDEX ix_exercise_slug ON exercise (slug);
CREATE INDEX ix_exercise_muscle_exercise_id ON exercise_muscle (exercise_id);
CREATE INDEX ix_exercise_muscle_muscle_role ON exercise_muscle (muscle, role);
