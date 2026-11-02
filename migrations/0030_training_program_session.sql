-- 0030_training_program_session.sql
--
-- Ticket 107b: the Program/Card/Slot template and the Session/Set log --
-- LVTM-0032's schema. Creates six tables: `program`, `card`, `slot`
-- (the mutable template) and `session`, `prescribed_set`, `logged_set`,
-- `session_rir` (the append-only log a Session freezes onto itself).
--
-- ## The freeze, and why there is no version side-table here
--
-- LVTM-0024's test is "does `mark(day) = satisfied / required` read this
-- field?" -- and under LVTM-0034 (109, not this ticket) the answer for a
-- Slot's `target_sets`/`rep_lo`/`rep_hi`/`load`/`exercise_id` will be yes,
-- which is normally exactly the signal that demands a version side-table
-- like `habit_schedule_version` (0003) or `task_due_date_version` (0017).
--
-- It does not get one here, deliberately (LVTM-0032's own argument,
-- mirroring `0021_food.sql`'s resolved-amount Entry): `prescribed_set` is
-- not a foreign key onto `slot` that a fold would have to dereference
-- as-of-the-date -- `open_session` COPIES each live Slot's five columns
-- onto a new `prescribed_set` row at the moment the Session opens, and
-- that row is never written again by anything in this migration's core
-- layer. There is no second value for `resolve_as_of` to ever need to
-- resolve, so the freeze satisfies LVTM-0024 by construction rather than
-- by lookup -- no `effective_from`, no next-boundary rule, no tiebreak to
-- get wrong (`core.versions.resolve_as_of`'s same-day tiebreak has
-- already shipped wrong once in this repo).
--
-- ⚠️ This is exactly why `prescribed_set` carries NO `deleted_at` and is
-- not soft-deletable: it is frozen history, not a live row a later edit
-- or soft-delete of its originating Slot may ever reach. `core/session_log
-- .py::session_detail` must read targets from `prescribed_set` alone --
-- the moment anything folds `session -> card -> slot` instead, the freeze
-- becomes decorative and editing the Program silently rewrites history,
-- the exact failure `task_due_date_version` (0017) exists to close on the
-- Task side.
--
-- ⚠️ Editing a Session's own frozen `prescribed_set` row after the day
-- closes (i.e. after `finished_at` is set) is a Correction (LVTM-0025),
-- not built in this phase -- `core/training/session_log.py` refuses `log_set`/
-- `void_set`/`set_rir` once a Session is finished, in code, since there is
-- no in-place-edit-with-audit-trail mechanism here yet for 109 to extend.
--
-- ## The ring position is a fold, never a stored cursor (LVTM-0032)
--
-- `card.position` orders a Program's Cards; `next_card` (`core/ring.py`)
-- computes `cards[finished_sessions % len(cards)]` fresh on every call,
-- where `finished_sessions` is `COUNT(*) FROM session WHERE program_id = ?
-- AND finished_at IS NOT NULL AND deleted_at IS NULL` -- no column on
-- `program` or anywhere else stores this count or an index into `cards`.
-- Voiding a finished Session (soft-deleting it) therefore rewinds the ring
-- by itself, and no date ever enters the computation (LVTM-0006).
--
-- ## Uniqueness protecting the ring: at most one OPEN Session per
-- (program_id, occurred_on)
--
-- `ux_session_one_open_per_program_day` is a partial unique index, the
-- exact shape `ux_habit_completion_live_date` (0003) and
-- `ux_area_unsorted_singleton` (0001) already establish in this repo:
-- unique on `(program_id, occurred_on)` WHERE the Session is still open
-- (`finished_at IS NULL AND deleted_at IS NULL`). Scoped to `program_id`
-- rather than globally, because two distinct Programs (a lifter running
-- both a lifting split and a separate mobility routine) may legitimately
-- each open one Session on the same calendar day; only a second *Session
-- of the same Program* on the same day is the corruption ticket 71/107
-- warn about. `open_session` (`core/training/sessions.py`) checks for an existing
-- open row before inserting and also catches the `IntegrityError` this
-- index raises on a lost race, so two concurrent opens for the same
-- Program/day always resolve to the one true row.
--
-- ## `load` is a scaled integer everywhere it appears (LVTM-0007)
--
-- `slot.load`, `prescribed_set.load` and `logged_set.load` are all
-- `INTEGER`, never `REAL` -- 22.5 lb is stored as `225`. No column in
-- this migration has REAL affinity.
--
-- ## AUTOINCREMENT on every table
--
-- None of the seven tables here is a singleton config table (the
-- `economy_state`/`bot_offset` exception CLAUDE.md carves out), so every
-- one gets a real `INTEGER PRIMARY KEY AUTOINCREMENT`.
--
-- The migration runner (core/db.py) wraps this file's statements in one
-- atomic transaction with schema_version bookkeeping, so applying this
-- migration and recording it can never be split by a crash. No
-- BEGIN/COMMIT here for that reason.

CREATE TABLE program (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    area_id        INTEGER NOT NULL REFERENCES area(id),

    -- Optional link to the Gym Habit this Program's completion prices
    -- against (ticket 109, not this ticket). NULL is legal -- a Program
    -- may exist before any Habit link is decided.
    habit_id       INTEGER REFERENCES habit(id),

    name           TEXT NOT NULL,

    -- Plain mutable flag, NOT versioned: nothing in this phase's fold
    -- reads it (there is no fold over these tables at all yet -- see the
    -- "nothing folds over training" test), so LVTM-0024's test does not
    -- yet reach it. Revisit if a later ticket makes any closed-period
    -- fold read `active`.
    active         INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),

    created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    deleted_at     TEXT
);

CREATE VIEW program_live AS
    SELECT * FROM program WHERE deleted_at IS NULL;

CREATE INDEX ix_program_area_id ON program (area_id);

CREATE TABLE card (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    program_id     INTEGER NOT NULL REFERENCES program(id),
    name           TEXT NOT NULL,

    -- Ring order (LVTM-0032). Not declared UNIQUE per program -- a
    -- reorder briefly needs to write positions in an order that could
    -- collide mid-transaction, and `core/training/programs.py::reorder_cards`
    -- rewrites the whole live ordering atomically in one call, so DB-level
    -- uniqueness would fight the very operation it would be protecting.
    position       INTEGER NOT NULL,

    deleted_at     TEXT
);

CREATE VIEW card_live AS
    SELECT * FROM card WHERE deleted_at IS NULL;

CREATE INDEX ix_card_program_id ON card (program_id);

CREATE TABLE slot (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    card_id        INTEGER NOT NULL REFERENCES card(id),
    exercise_id    INTEGER NOT NULL REFERENCES exercise(id),
    position       INTEGER NOT NULL,
    target_sets    INTEGER NOT NULL CHECK (target_sets > 0),
    rep_lo         INTEGER NOT NULL CHECK (rep_lo > 0),
    rep_hi         INTEGER NOT NULL CHECK (rep_hi >= rep_lo),

    -- Scaled integer (LVTM-0007): 22.5 lb is 225.
    load           INTEGER NOT NULL CHECK (load >= 0),

    deleted_at     TEXT
);

CREATE VIEW slot_live AS
    SELECT * FROM slot WHERE deleted_at IS NULL;

CREATE INDEX ix_slot_card_id ON slot (card_id);

CREATE TABLE session (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    program_id     INTEGER NOT NULL REFERENCES program(id),

    -- Which Card was chosen at open time -- recorded for display/audit
    -- only. ⚠️ NEVER read to resolve a Session's targets; that is exactly
    -- the join this migration's header forbids. Targets come from this
    -- Session's own `prescribed_set` rows alone.
    card_id        INTEGER NOT NULL REFERENCES card(id),

    occurred_on    TEXT NOT NULL,
    opened_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    finished_at    TEXT,

    source         TEXT NOT NULL CHECK (source IN ('bot', 'web', 'script')),

    deleted_at     TEXT
);

CREATE VIEW session_live AS
    SELECT * FROM session WHERE deleted_at IS NULL;

CREATE INDEX ix_session_program_id ON session (program_id);

-- At most one OPEN Session per (program_id, occurred_on) -- see this
-- file's header for why the scope is per-Program and why `core/sessions
-- .py::open_session` also handles the IntegrityError this raises.
CREATE UNIQUE INDEX ux_session_one_open_per_program_day
    ON session (program_id, occurred_on)
    WHERE finished_at IS NULL AND deleted_at IS NULL;

CREATE TABLE prescribed_set (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id     INTEGER NOT NULL REFERENCES session(id),
    exercise_id    INTEGER NOT NULL REFERENCES exercise(id),
    position       INTEGER NOT NULL,
    target_sets    INTEGER NOT NULL CHECK (target_sets > 0),
    rep_lo         INTEGER NOT NULL CHECK (rep_lo > 0),
    rep_hi         INTEGER NOT NULL CHECK (rep_hi >= rep_lo),

    -- Scaled integer (LVTM-0007), copied verbatim from the Slot at open
    -- time.
    load           INTEGER NOT NULL CHECK (load >= 0)

    -- Deliberately NO `deleted_at`. This row is frozen history (see this
    -- file's header) -- soft-delete implies a live/editable row that a
    -- read-through-`_live`-view convention filters, and nothing here is
    -- ever meant to be filtered out of a Session's own past. Removing a
    -- Slot from a Card must not, and structurally cannot, reach this
    -- table at all.
);

CREATE INDEX ix_prescribed_set_session_id ON prescribed_set (session_id);

CREATE TABLE logged_set (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id          INTEGER NOT NULL REFERENCES session(id),
    prescribed_set_id   INTEGER NOT NULL REFERENCES prescribed_set(id),
    set_no              INTEGER NOT NULL CHECK (set_no > 0),
    reps                INTEGER NOT NULL CHECK (reps >= 0),

    -- Scaled integer (LVTM-0007).
    load                INTEGER NOT NULL CHECK (load >= 0),

    source              TEXT NOT NULL CHECK (source IN ('bot', 'web', 'script')),

    -- Voidable, never hard-deleted (LVTM-0002) -- a mis-logged set is
    -- marked void and any future fold skips it; the row survives so the
    -- mistake stays visible, mirroring `habit_completion.voided_at`.
    voided_at           TEXT
);

CREATE VIEW logged_set_live AS
    SELECT * FROM logged_set WHERE voided_at IS NULL;

CREATE INDEX ix_logged_set_session_id ON logged_set (session_id);
CREATE INDEX ix_logged_set_prescribed_set_id ON logged_set (prescribed_set_id);

CREATE TABLE session_rir (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id          INTEGER NOT NULL REFERENCES session(id),
    prescribed_set_id   INTEGER NOT NULL REFERENCES prescribed_set(id),

    -- The three RIR buttons: 0 = failed, 1 = 1-2 left, 3 = 3+ left. Not a
    -- fold, not corrected via a second row -- `core/training/session_log.py::set_rir`
    -- overwrites in place, the same "recorded, never folded, self-reported"
    -- treatment `habit_pause.reason` already gets (LVTM-0014).
    rir                 INTEGER NOT NULL CHECK (rir IN (0, 1, 3))
);

-- At most one RIR value per prescribed_set, made structurally impossible
-- to violate rather than merely enforced by `set_rir`'s upsert -- the
-- same belt-and-suspenders `ux_exercise_muscle_one_role` (0029) already
-- establishes in this feature.
CREATE UNIQUE INDEX ux_session_rir_one_per_prescribed_set
    ON session_rir (prescribed_set_id);

CREATE INDEX ix_session_rir_session_id ON session_rir (session_id);
