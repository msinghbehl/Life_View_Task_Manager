# 173 — System lines: Areas, XP rates, Task reminder leads

Status: ready-for-agent (after 172 merges)
Batch: goal-shaping agent, slice 8 of [165](165-the-goal-shaping-agent.md).

## Why

The last configuration a re-shape may need: filing (Areas), the economy's
base rates, and push settings. Each is a gated line whose impact makes the
blast radius impossible to miss — an XP rate is **global**, so "make the
licence Habits worth more" re-prices every Habit you have.

## Decided 2026-12-06 (orchestrator, under the user's standing go-ahead)

**Push settings = a Task's `reminder_lead_minutes` only.** The Check-in, Last
Call and Countdown windows are code constants in `notifier_ops/schedule.py`,
not stored settings; making them editable would be a new domain decision
(LVTM-0015 owns *when* things push), not a Change set line. Revisit if the
user asks to move a window.

# Implementation spec

## Decisions

- **D1. Line kinds**:

  | kind | payload | writer |
  |---|---|---|
  | `area_create` | `label, description` | `core.areas.create_area` |
  | `area_rename` | `area_id, label` | `core.areas.rename_area` |
  | `area_merge` | `area_id, into_area_id` | `core.areas.retire_area(conn, area_id, reassign_to_id=into_area_id)` |
  | `xp_rate_set` | `event, xp` | `core.economy.xp_rates.set_xp_rate(…, effective_from=next_day_boundary(today))` |
  | `task_reminder_lead` | `task_id, minutes` (null clears) | the existing writer for `item.reminder_lead_minutes` (find it; `core.items_edit.edit_item` or `set_due_date`) |

  `area_create` is a create (referenceable). `event` parses through
  `XpEvent`. Merging into Unsorted or into itself is refused by the writer
  or by `parse_line`.
- **D2. Impacts**:
  - `area_merge`: `Merges "Career" into "Work": re-files 23 Tasks, 4 Habits,
    1 Program and their history.` — counts per area-bearing table read on
    the copy before the merge (`core.areas._discover_area_bearing_tables` is
    the list; make a public wrapper rather than importing the private name).
  - `xp_rate_set`: `From 2026-12-07: habit completion 10 → 15 XP — applies to
    all 9 Habits, not one. Last 30 days at the new rate: +340 XP.` — the
    30-day figure is `core.economy.fold`'s windowed growth recomputed on the
    copy with the new row back-dated to the window start **in a second
    throwaway copy** (the hypothetical must never be the applied row).
  - `area_create` / `area_rename`: plain before → after.
  - `task_reminder_lead`: `"Book the test": reminder 30 → 60 min before.`
- **D3. Context** gains `xp_rates` (event, xp in force) and each open Task's
  `reminder_lead_minutes`.

## Tests

- pytest: each kind applies; merge counts literal on a fixture; the XP impact
  names the count of affected entities and a 30-day delta that matches an
  independent fold on a hand-built copy; the hypothetical copy never leaks
  (the applied `xp_rate` row has `effective_from = tomorrow`); merge into
  Unsorted refused.

**Mutation proofs:** apply the XP hypothetical's back-dated row on the real
dry-run copy (the "applied row is tomorrow" test fails); drop a table from
the merge count; let `xp_rate_set` take an arbitrary event string.

Gate: `scripts/verify-all` green.

## Out of scope

Push windows (above); cardio (164, then slice 9).

## Decided 2026-12-07 (orchestrator, on the implementer's stop-and-report)

- **`task_reminder_lead` is dropped.** Nothing writes `item.reminder_lead_minutes`
  and nothing but Snooze writes `due_time`, so no Task can fire a Reminder;
  the line would be a write that changes nothing observable. Moved to
  [174](../backlog/174-tasks-need-a-due-time.md). 173 ships `area_create`,
  `area_rename`, `area_merge`, `xp_rate_set`; D3 drops the reminder context.
- **Merge nouns.** `item` holds every Item kind, and `view`/`motivation` carry
  `area_id` too: the merge impact counts Items by `kind` (Tasks, Notes, …) and
  names every other area-bearing table through a table→noun map; a table with
  no noun in the map is still counted (as its table name), never skipped.

## Comments

**2026-12-07 — accepted by the orchestrator at `abb6672`.** Implementer's
`verify-all` PASS 52 steps (`.verify-runs/verify-all-2026-12-07T11-30-21Z.txt`).
Re-verified: full pytest `5053 passed, 19 skipped`, ruff clean; mutant "applied
rate dated today" re-run by hand (red), restored.

Departures accepted: `area_id` on create lines (and goal_edit) accepts a
`{"line": N}` reference to an `area_create`; XP impact reads "Applies to every
Habit (N now), not one."; a negative XP rate is refused; the 30-day window is
today−29..today; merge counts include soft-deleted rows, as `retire_area`
re-points them.
