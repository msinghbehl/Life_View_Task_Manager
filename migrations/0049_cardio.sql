-- 0049_cardio.sql
--
-- Ticket 175, slice 1 of 164: the storage for cardio (LVTM-0043).
--
-- Cardio lives in its own three tables and never in `slot`,
-- `prescribed_set` or `logged_set` (175 D0). A cardio row in `slot` would
-- need dummy sets, reps and load, and every strength fold would read it by
-- accident: Coverage counts sets per muscle, and the dataset tags its
-- cardio rows `quadriceps`. Separate tables make that impossible.
--
-- `exercise.kind` is stored, not derived (LVTM-0043): a user-added cardio
-- row carries nothing else that says what it is. `added_by` separates the
-- curated dataset from what the user typed in. Every existing row is a
-- dataset strength row, which the two defaults say.
--
-- `cardio_slot` mirrors `slot` (0030, 0033, 0040). The range is whole
-- minutes. `increment` NULL means the default of 5 and 0 is an interval
-- Slot that never grows. `seeded_after_session_id` means what it means on
-- `slot`.
--
-- `prescribed_bout` is the frozen copy `open_session` takes, exactly like
-- `prescribed_set`, and like it has no `deleted_at`.
--
-- `bout` is the log. A standalone Bout has neither a Session nor a
-- prescription, and a Session-bound one has both, which the pairing CHECK
-- holds. `performed_on` is a Pacific date (LVTM-0008). Distance is metres
-- (175 D0b). Amounts are integers (LVTM-0007) and never zero or negative.
-- A Bout is voided, never deleted (LVTM-0002).
--
-- The migration runner (core/db.py) wraps this file in one atomic
-- transaction with schema_version bookkeeping.

ALTER TABLE exercise ADD COLUMN kind TEXT NOT NULL DEFAULT 'strength'
    CHECK (kind IN ('strength', 'cardio'));
ALTER TABLE exercise ADD COLUMN added_by TEXT NOT NULL DEFAULT 'dataset'
    CHECK (added_by IN ('dataset', 'user'));

CREATE TABLE cardio_slot (
    id                       INTEGER PRIMARY KEY AUTOINCREMENT,
    card_id                  INTEGER NOT NULL REFERENCES card(id),
    exercise_id              INTEGER NOT NULL REFERENCES exercise(id),
    position                 INTEGER NOT NULL,
    min_lo                   INTEGER NOT NULL CHECK (min_lo > 0),
    min_hi                   INTEGER NOT NULL CHECK (min_hi >= min_lo),
    zone                     INTEGER NOT NULL CHECK (zone BETWEEN 1 AND 5),
    increment                INTEGER CHECK (increment IS NULL OR increment >= 0),
    notes                    TEXT,
    seeded_after_session_id  INTEGER NOT NULL DEFAULT 0,
    deleted_at               TEXT
);

CREATE VIEW cardio_slot_live AS
    SELECT * FROM cardio_slot WHERE deleted_at IS NULL;

CREATE INDEX ix_cardio_slot_card_id ON cardio_slot (card_id);

CREATE TABLE prescribed_bout (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id   INTEGER NOT NULL REFERENCES session(id),
    exercise_id  INTEGER NOT NULL REFERENCES exercise(id),
    position     INTEGER NOT NULL,
    min_lo       INTEGER NOT NULL CHECK (min_lo > 0),
    min_hi       INTEGER NOT NULL CHECK (min_hi >= min_lo),
    zone         INTEGER NOT NULL CHECK (zone BETWEEN 1 AND 5),
    notes        TEXT
);

CREATE INDEX ix_prescribed_bout_session_id ON prescribed_bout (session_id);

CREATE TABLE bout (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id          INTEGER REFERENCES session(id),
    prescribed_bout_id  INTEGER REFERENCES prescribed_bout(id),
    exercise_id         INTEGER NOT NULL REFERENCES exercise(id),
    performed_on        TEXT NOT NULL,
    duration_s          INTEGER NOT NULL CHECK (duration_s > 0),
    distance_m          INTEGER CHECK (distance_m IS NULL OR distance_m > 0),
    zone                INTEGER NOT NULL CHECK (zone BETWEEN 1 AND 5),
    avg_hr              INTEGER CHECK (avg_hr IS NULL OR avg_hr BETWEEN 30 AND 250),
    source              TEXT NOT NULL CHECK (source IN ('bot', 'web', 'script')),
    voided_at           TEXT,
    CHECK ((session_id IS NULL) = (prescribed_bout_id IS NULL))
);

CREATE VIEW bout_live AS
    SELECT * FROM bout WHERE voided_at IS NULL;

CREATE INDEX ix_bout_session_id ON bout (session_id);
CREATE INDEX ix_bout_performed_on ON bout (performed_on);
