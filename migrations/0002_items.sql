-- 0002_items.sql
--
-- Creates the Item table (ticket 23) and its `_live` read view
-- (LVTM-0002): every captured Task/Idea/Note, the Promote link, and
-- soft-delete.
--
-- No BEGIN/COMMIT here: the migration runner (core/db.py) wraps this
-- file's statements together with its own schema_version bookkeeping in
-- one atomic transaction, so applying a migration and recording it can
-- never be split by a crash.

CREATE TABLE item (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,

    -- Every Item is exactly one of Task / Idea / Note (CONTEXT.md
    -- "Captured things") — a real code enum in core/items.py, this
    -- column is its storage form.
    kind               TEXT NOT NULL CHECK (kind IN ('Task', 'Idea', 'Note')),

    body               TEXT NOT NULL,

    -- Exactly one Area, required, on every Item. A stale FK (pointing
    -- at a *retired* area row) still satisfies this constraint, since
    -- soft-delete never removes the row — `validate_area_id` is what
    -- actually keeps a retired or Unsorted id unwritable by hand
    -- (core/areas.py). This FK only rules out a wholly unknown id.
    area_id            INTEGER NOT NULL REFERENCES area(id),

    status             TEXT NOT NULL CHECK (status IN ('Open', 'Done', 'Promoted', 'Deleted')),

    -- Dateless by default. An Open Loop is a derived query over this
    -- column (WHERE due_date IS NULL) — there is deliberately no
    -- separate "is_open_loop" flag anywhere.
    due_date           TEXT,

    -- The Promote link: a polymorphic pointer to what this Item became.
    -- Deliberately NOT a DB foreign key — Goal and Habit tables do not
    -- exist until phases 3-4, and even the Task case (which does have a
    -- real `item` row to point at) is left as a plain column so the
    -- mechanism is uniform across all three target kinds. Phases 3 and 4
    -- become the only real callers that supply a genuine Goal/Habit row
    -- id once those tables land.
    promoted_to_kind   TEXT CHECK (promoted_to_kind IN ('Task', 'Goal', 'Habit')),
    promoted_to_id     INTEGER,

    created_at         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    deleted_at         TEXT,

    -- Only a Task ever reaches status Done — Idea and Note never do
    -- (CONTEXT.md's "Task = will do, Idea = might do, Note = just
    -- know"). Enforced in core/items.py too; this is defense in depth.
    CHECK (status != 'Done' OR kind = 'Task'),

    -- Only Idea and Task are ever legal Promote *sources* (the four
    -- transitions are Idea->Task, Idea->Goal, Idea->Habit, Task->Habit
    -- — Note never promotes).
    CHECK (promoted_to_kind IS NULL OR kind IN ('Idea', 'Task')),

    -- Reaching status Promoted always sets the link in the same write.
    CHECK (status != 'Promoted' OR promoted_to_kind IS NOT NULL),
    -- The link, once set, survives only through Promoted or a later
    -- Deleted (delete_item may soft-delete an already-Promoted item
    -- without disturbing its link) — never through Open or Done.
    CHECK (promoted_to_kind IS NULL OR status IN ('Promoted', 'Deleted')),
    CHECK ((promoted_to_kind IS NULL) = (promoted_to_id IS NULL))
);

-- Reads go through this view; writes go to the table (LVTM-0002). A
-- Deleted item drops out of this list but its row is never removed —
-- `get_item` (core/items.py) reads the table directly and stays able to
-- return it, mirroring `core.areas.get_area`.
CREATE VIEW item_live AS
    SELECT * FROM item WHERE deleted_at IS NULL;

-- Speeds up `retire_area`'s re-pointing UPDATE and any per-Area listing.
CREATE INDEX ix_item_area_id ON item (area_id);
