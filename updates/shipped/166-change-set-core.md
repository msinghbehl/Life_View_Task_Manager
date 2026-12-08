# 166 — Change set core

Status: ready-for-agent
Batch: goal-shaping agent, slice 1 of [165](165-the-goal-shaping-agent.md).
Decisions: [LVTM-0042](../../docs/adr/0042-the-agent-proposes-only-the-app-applies.md);
terms **Change set**, **Re-shape**, **Standing fact** in `CONTEXT.md`.

## Why

Everything else in 165 — the review screen, the Telegram ✅, the MCP server —
stores, shows or approves a **Change set**. This slice builds the thing itself
in `core/`, with no surface: a pending set of configuration lines, each with a
reason and a computed **impact**, dry-run through the real writers on a copy of
the database, refused whole on any failure, one pending at a time, re-run at
approval.

# Implementation spec

## Facts from the code this spec rests on (read before changing anything)

- **Every core writer commits on its own** (`conn.commit()` in
  `create_habit`, `supersede_bound`, `set_entity_weight`, …). A dry run
  therefore **cannot** be a transaction rolled back: the first writer would
  commit it. It runs on a copy.
- **A Habit has no `archived_from`.** Its archive is `core.habits.delete_habit`
  (soft-delete), and `core/liveness.py::in_force_on` reads `deleted_at` as
  "archived from that Pacific day": in force before, not on or after. An
  Allowance archives with `core.allowances.archive_allowance(…, archived_from)`.
- `core.habits.supersede_schedule` already **refuses a schedule-kind switch**
  (raises `ValueError`); an Allowance's direction and period have no
  supersede path at all. The Change set adds no refusal of its own for these —
  it lets the real writer refuse inside the dry run.
- `source` columns are `CHECK (source IN ('bot','web','script'))`. A Change
  set adds no fourth source: whoever approves passes the surface that wrote
  the rows (slice 2's Telegram ✅ will pass `Source.BOT`).

## Decisions

- **D1. Storage — `migrations/0046_change_set.sql`.** Append-only from the
  moment it is written (see the repo's migration rule).
  - `change_set`: `id`, `summary TEXT NOT NULL` (the agent's one-line title),
    `status TEXT NOT NULL CHECK (status IN ('pending','superseded','applied','partial','discarded'))`,
    `created_at` (UTC ISO default, as elsewhere), `decided_at TEXT NULL`.
  - A **partial unique index** makes "one pending" a database fact:
    `CREATE UNIQUE INDEX ux_change_set_one_pending ON change_set(status) WHERE status = 'pending';`
  - `change_set_line`: `id`, `change_set_id` FK, `position INTEGER NOT NULL`
    (1-based, `UNIQUE(change_set_id, position)`), `kind TEXT NOT NULL`
    (**no CHECK** — kinds grow in slices 4–9; the Python enum in D2 is the
    boundary), `payload_json TEXT NOT NULL`, `reason TEXT NOT NULL`,
    `reason_source TEXT NOT NULL CHECK (reason_source IN ('log','chat','standing_fact'))`
    (`standing_fact` is accepted now so slice 4 needs no table rebuild),
    `deselected INTEGER NOT NULL DEFAULT 0 CHECK (deselected IN (0,1))`,
    `shown_impact TEXT NOT NULL`, `applied_entity_id INTEGER NULL`,
    `applied_at TEXT NULL`.
  - ⚠️ `shown_impact` is **what you were shown**, stored as a record — like a
    Receipt's text — not a derived figure the app reads back as truth
    (LVTM-0006). It exists only so approval can tell whether the impact moved.

- **D2. Line kinds — `core/change_sets/lines.py`.** A `LineKind` enum and one
  frozen dataclass per kind, parsed from `(kind, payload: dict)` by
  `parse_line`, which rejects an unknown kind, an unknown or missing key, and
  a wrong type with a `ValueError` naming the field. Slice-1 kinds and the
  writer each one calls:

  | kind | writer |
  |---|---|
  | `goal_create` | `core.goals.create_goal` |
  | `goal_edit` | `core.goals_edit.edit_goal` (its own fields only) |
  | `goal_link` / `goal_unlink` | `core.goal_progress.link_to_goal` / `unlink_from_goal` |
  | `habit_create` | `core.habits.create_habit` |
  | `habit_supersede` | `core.habits.supersede_schedule` |
  | `habit_archive` | `core.habits.delete_habit` |
  | `allowance_create` | `core.allowances.create_allowance` |
  | `allowance_supersede` | `core.allowances.supersede_bound` |
  | `allowance_archive` | `core.allowances.archive_allowance` (from the next day boundary, `core.versions.next_day_boundary(today)`) |
  | `task_create` | `core.items.create_item` (`Kind.TASK`) |
  | `weight_set` | `core.economy.xp_rates.set_entity_weight` (from `next_day_boundary(today)`) |

  One dispatcher, `apply_line(conn, line, refs, today, source) -> int | None`
  (the created id, or `None`), is the **only** place a line touches a writer;
  the dry run and the real apply both call it. Every id field may instead be a
  **reference** `{"line": N}` (D3). Enum-valued fields (schedule kind,
  direction, period, unit, goal kind, weight) are parsed through the existing
  enums, never stored off-list.

- **D3. References between lines.** An id field written `{"line": N}` means
  "the id line N created". `N` must be lower than the line's own position and
  name a `*_create` line; otherwise `parse`/`propose` refuses. If line N is
  **deselected** while a selected line references it, approval refuses with
  "line M needs line N" — a dependent line is never silently dropped or
  applied against nothing.

- **D4. Dry run — `core/change_sets/dry_run.py`.**
  `dry_run(conn, lines, today) -> DryRunResult` copies the live database into
  `sqlite3.connect(":memory:")` with `conn.backup(copy)` (same `row_factory`),
  then for each selected line, in position order: computes the impact's
  *before* figures on the copy, calls `apply_line` on the copy, computes the
  *after* figures, and renders the impact text (D5). **The live connection is
  never written.** Any exception from parsing, a writer or an impact becomes
  a `DryRunFailure(position, message)` and stops the run.

- **D5. Impacts — `core/change_sets/impacts.py`.** Deterministic text, built
  only from figures read on the copy (no model text, no wall clock — `today`
  is a parameter everywhere). Slice-1 wording, one function per kind:
  - `habit_archive`: `Ends a 41-day streak; Best 63 unchanged.` /
    `No running streak; Best 63 unchanged.` — from `core.habit_log.current_streak`
    and `best_streak` read *before* the delete.
  - `habit_supersede`: `From 2026-12-07: Mon Wed Fri → Mon Wed` (or `3×/week → 4×/week`),
    the date read back from the new version row on the copy.
  - `allowance_supersede`: `From 2026-12-07: 2400 → 2100 kcal` (scaled
    integers through the unit's existing formatter).
  - `allowance_archive`: `Stops being due from 2026-12-07; ends a 5-day streak.`
    (`core.allowance_log.current_streak`; the period word from the Allowance).
  - `weight_set`: `From 2026-12-07: weight standard → heavy.`
  - `*_create`: `New Habit "Driving practice" in Personal, from 2026-12-07.`
    plus one `Permanent: …` line naming every permanent field (schedule kind
    and days/count for a Habit; direction, period and unit for an Allowance;
    kind and, if dated, target date for a Goal), reusing the wording in
    `bot_ops/execute_creates.py` where it exists.
  - `goal_edit`: one `field: old → new` per changed field.
  - `goal_link` / `goal_unlink`: `"Driving practice" now serves "Driver's licence".`
  Names come from the copy, so a reference to an earlier line shows the new
  row's real name.

- **D6. Propose — `core/change_sets/store.py`.**
  `propose_change_set(conn, summary, lines: list[ProposedLine], today) -> int`.
  A `ProposedLine` is `(kind, payload, reason, reason_source)`. Validates
  every line (non-empty reason; `reason_source` in the enum), dry-runs the
  whole set, and on **any** failure raises `ChangeSetRefused(position, message)`
  having **stored nothing**. On success, in one transaction it marks any
  existing pending set `superseded` (with `decided_at`) and inserts the new set
  and its lines with their `shown_impact`. An empty set is refused.

- **D7. Deselect — `set_line_selected(conn, set_id, position, selected)`.**
  Only on a `pending` set; anything else raises. Editing a line's payload or
  reason is not offered: a different line is a new proposal.

- **D8. Approve — `approve_change_set(conn, set_id, today, source) -> ApprovalResult`.**
  The set must be `pending`. Then, in this order:
  1. Check references against deselection (D3) → `Refused`.
  2. Re-run the dry run on a **fresh copy** with the selected lines →
     a failure returns `Refused(position, message)`; the set stays pending.
  3. Compare each selected line's new impact to its `shown_impact`. If any
     differ, store the new texts as `shown_impact` and return
     `ImpactsChanged(positions)` **without applying anything** — the next
     approve call, if nothing moved again, applies.
  4. Apply each selected line on the live connection through `apply_line`,
     in position order, writing `applied_entity_id` and `applied_at` after each.
     Status `applied`, `decided_at` set → `Applied`.
  ⚠️ Because the writers commit individually, a line that raises in step 4
  leaves the earlier lines applied: mark the set `partial`, stop, and return
  `PartiallyApplied(applied_positions, failed_position, message)`. Step 2 ran
  moments earlier on the same state, so this only happens if something wrote
  in between; it is reported, never hidden, and never retried automatically.
  Making the writers transactional is out of scope.

- **D9. Discard — `discard_change_set(conn, set_id)`**: a pending set becomes
  `discarded`. Reads: `get_change_set(conn, set_id)` returning the set and its
  lines (parsed payloads, reason, source, selection, shown impact) and
  `pending_change_set(conn)`.

- **D10. No surface in this slice.** No `api_routes/`, `bot_ops/`, `bot.py`
  or `web/` change. Files under ~300 lines each (`lines.py`, `dry_run.py`,
  `impacts.py`, `store.py`, `approve.py` in `core/change_sets/`); split if
  larger. No `print`. Result types are frozen dataclasses.

## Tests (pytest, `tests/test_166_*.py`, written first)

- **Each kind** dry-runs and applies: the row exists on live after approve,
  with the expected Version/`archived_from`/`deleted_at`/weight `effective_from`.
- **The dry run never writes live:** `conn.total_changes` unchanged and a
  checksum over every table's rows identical before and after `propose`
  (including a set containing a `habit_archive`).
- **Refuse whole:** a set whose 3rd line is a schedule-kind switch via
  `habit_supersede` raises `ChangeSetRefused(3, …)` and leaves no
  `change_set` row; same for an unknown kind, a missing payload key, an empty
  reason, a bad `reason_source`, a forward reference.
- **References:** `goal_create` + `habit_create` + `goal_link` referencing both
  applies with the right ids; deselecting the `goal_create` makes approve
  return `Refused` naming both lines.
- **One pending:** a second propose supersedes the first; a raw `INSERT` of a
  second pending row raises `IntegrityError` (the index, not Python, holds it).
- **Impact moved:** propose a `habit_archive` on a Habit with a 3-day streak,
  then log a completion for today, then approve → `ImpactsChanged([1])`, nothing
  archived; approve again → `Applied`, and `shown_impact` reads the new streak.
- **Impact text** for each D5 kind, asserted literally on fixture data.
- **Partial:** monkeypatch the second line's writer to raise during apply only
  (not during the dry run) → `PartiallyApplied([1], 2, …)`, status `partial`,
  line 1's row exists, line 3's does not.
- **Deselect/discard** only on pending; approve on a non-pending set raises.

**Mutation proofs** (each must turn a named test red, then be restored; `cmp`
the file against a backup so a no-op mutant is caught):
1. `dry_run` applies on `conn` instead of the copy → the never-writes-live test fails.
2. `approve_change_set` skips step 3 → the impact-moved test fails.
3. Drop the partial unique index from the migration (in a scratch DB) → the
   `IntegrityError` test fails.
4. Approve ignores `deselected` → a deselect test fails.
5. Over-aggressive: `propose` refuses any set containing `habit_archive` →
   the per-kind test fails.

Gate: `scripts/verify-all` green; the report cites its `.verify-runs/` file.

## Out of scope

HTTP routes, MCP, the review screen, Telegram approval (slices 2–3); Standing
facts beyond accepting the `standing_fact` source value (slice 4); Re-shape
(5); Correction/Backfill lines (6); Program lines (7); Areas, `xp_rates`, push
settings (8); cardio (9). Making core writers transactional.

## Comments

**2026-12-06 — accepted by the orchestrator at `2e36c4b`** (not yet merged, so
not yet moved to `shipped/`). Implementer's `verify-all` PASS 51 rows,
`.verify-runs/verify-all-2026-12-07T05-24-02Z.txt` (run on the tree just before
its commit). Re-verified independently: full pytest `4888 passed, 19 skipped`
(baseline 4850 + 38), ruff clean, and three mutants re-run by hand — dry run on
`conn` (29 tests red), skip the moved-impact check (1 red), ignore `deselected`
(1 red) — each restored to green.

Spec amendments the implementation made, accepted:
- The never-writes-live test checks a checksum over every table **except**
  `change_set`/`change_set_line` (propose must write those), plus
  `total_changes` grew by exactly `1 + len(lines)`.
- Weight is `"light"/"standard"/"heavy"` in the payload, mapped to 1/2/3 —
  there is no weight enum.
- Units print as `bot_ops/execute_creates.py` does (`2100 CALORIES`), not
  `kcal`. A friendlier suffix belongs to slice 2's screen.
- `*_create` lines start on the **approval day** (as the bot's `confirm_create`
  does); approving on a later day than proposing moves the impact once.
- A whole-set refusal (empty set, nothing selected) uses position 0.
- A reference must name a `*_create` of the right entity kind.
