# 32 — Edit any field on any Goal, Habit, Allowance or Task

Status: needs-triage

## What

There is no general edit path. Today you can Supersede or Correct an
Allowance's **bound** and a Habit's **schedule** (`api_routes/versions.py`),
and that is the entire edit surface. Everything else — a name, an Area, a
Goal's target date or target value, a Task's due date, a Habit's Area — can
only be set at creation.

Wanted: change any field on any entity, from the web UI.

## Why it is not just "add a PATCH route"

⚠️ The fields split three ways, and the split is already settled — the work
is applying it, not deciding it:

1. **Versioned fields** — anything `mark(day) = satisfied ÷ required` reads
   ([LVTM-0024](../../docs/adr/0024-anything-the-closed-period-fold-reads-is-versioned.md)).
   An Allowance's `bound`, a Habit's `schedule`, a Task's `due_date`. These
   already have version side-tables and already have Supersede/Correct
   routes for two of the three. `task_due_date_version` (migration 0017)
   has no HTTP surface yet — that is a real gap this ticket closes.
2. **Refused fields** — `direction`, `period`, `schedule_kind`. Not
   editable at all, by design: they change what a *period is*, so a streak
   spanning both is not a number. The edit UI must **refuse** these with
   the archive-and-recreate explanation, never quietly offer them. A
   refused edit is not a missing feature.
3. **Plain mutable fields** — `name`, `area_id`, a Goal's `target_value`.
   LVTM-0024 excludes these deliberately: re-filing an Area *should*
   re-file its history. These need a simple `PATCH` and nothing more.

So the ticket is mostly: build the plain-`PATCH` path for group 3, expose
the existing versioned path for `due_date`, and make group 2 visibly
refused rather than absent.

## Notes

- `core.motivation` has no edit primitive either — `api_routes/motivation.py`
  currently writes `body`/`caption` via inline SQL in the route, flagged in
  its own docstring. Fold that into this ticket's group-3 work so `core/`
  owns the write.
- Renaming an Area is listed as web-only in
  [LVTM-0009](../../docs/adr/0009-bot-records-events-web-configures.md) and
  stays that way; this ticket does not touch the bot.
