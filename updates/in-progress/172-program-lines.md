# 172 — Program lines: re-structure a Program, never a load

Status: ready-for-agent (after 171 merges)
Batch: goal-shaping agent, slice 7 of [165](165-the-goal-shaping-agent.md).
Decisions: LVTM-0042 (amends LVTM-0035: a Program may be built **by
interview**, behind the gate); LVTM-0033 stands — **loads are the fold's**.

## Why

The agent may add, remove or swap exercises in Slots, add or retire Cards,
change a Slot's set count or rep range, and build a whole new Program — every
exercise your choice, offered as a question in the chat. It never writes a
weight. The impact shows the Program's **Coverage** before → after, and which
exercises need equipment you have not marked available.

# Implementation spec

## Facts from the code

- Writers: `core.training.programs.create_program / edit_program /
  delete_program / create_card / edit_card / reorder_cards / delete_card`,
  `core.training.slots.create_slot / edit_slot / reorder_slots / delete_slot`.
- `slot.load` is `NOT NULL`; `create_slot` requires `load`. A brand-new
  exercise opens at `load = 0` ("pick your weight") and calibrates for 14
  days (`core/training/calibration.py`, ticket 139); an exercise already
  logged in the Program is opened by the progression fold.
- Coverage: `core.training.coverage.audit_program(conn, program_id, today)`
  → per muscle `{weekly_sets, status}`; equipment: `core.training.equipment.
  is_available` / `available_exercises`; exercise availability:
  `core.training.exercise_availability.is_unavailable`.

## Decisions

- **D1. Line kinds**:

  | kind | payload | writer |
  |---|---|---|
  | `program_create` | `area_id, name, habit_id?, active?` | `create_program` |
  | `program_edit` | `program_id, name?, habit_id?, active?` | `edit_program` |
  | `program_retire` | `program_id` | `delete_program` |
  | `card_create` | `program_id, name, position?` | `create_card` |
  | `card_edit` | `card_id, name` | `edit_card` |
  | `card_retire` | `card_id` | `delete_card` |
  | `card_reorder` | `program_id, card_ids` | `reorder_cards` |
  | `slot_create` | `card_id, exercise_id, target_sets, rep_lo, rep_hi, position?, increment?` | `create_slot(…, load=0)` |
  | `slot_edit` | `slot_id, exercise_id?, target_sets?, rep_lo?, rep_hi?, increment?` | `edit_slot` |
  | `slot_retire` | `slot_id` | `delete_slot` |
  | `slot_reorder` | `card_id, slot_ids` | `reorder_slots` |

  ⚠️ **No payload has a `load` field**, and `parse_line` refuses one
  ("loads come from the training log"). `slot_create` always passes
  `load=0`; `slot_edit` never passes `load`. `program_create`,
  `card_create`, `slot_create` are creates (referenceable by `{"line": N}`),
  so a whole new Program is one set: program → cards → slots.
- **D2. Impacts** (on the copy, before/after):
  - slot/card lines: `Push day: + Standing Calf Raise 3 × 10–15 (opens at
    pick-your-weight, calibrates 14 days).` / `− Leg Extension.` /
    `Bench Press: 3 → 4 sets.`
  - Every set containing any Program line ends with **one Coverage impact
    per touched Program**, attached to the **last** Program line of that
    Program: `Coverage: calves 0 → 4.5 (below MEV → below MEV), chest 9 → 12
    (below MEV → in band).` listing only muscles whose figure changed.
  - An exercise whose equipment is not available or which is marked
    unavailable adds `⚠️ needs <equipment>, which you have not marked
    available.` — a warning, not a refusal.
- **D3. Interview rule.** Program lines accept `reason_source` `chat` or
  `log` only (a Standing fact may *inform*, the choice is still yours in
  the chat). `instructions.md` adds: build a new Program by interview — ask
  days per week, equipment, injuries and experience; offer exercises as a
  question with two or three options and use the user's choice; quote it in
  the reason; never invent a load; call `get_life_view_context` for the
  current Program, Coverage and equipment.
- **D4. Context.** `GET /change-sets/context` gains `programs`: each live
  Program with its Cards in ring order, each Slot (`id, exercise_id,
  exercise name, target_sets, rep_lo, rep_hi, increment`, no load), the
  `audit_program` Coverage, and the equipment inventory. And
  `GET /change-sets/exercises?q=` → `core.training.exercise_search` results
  (id, name, equipment, primary muscles, unavailable flag), with an MCP tool
  `search_exercises(q)` — the sixth tool; update 168's exact-tool-list test
  to the new six, still none approving.

## Tests

- pytest: each kind applies; a `load` key anywhere refused; `slot_create`
  writes `load = 0`; `slot_edit` leaves `load` unchanged; a whole Program
  (program → 2 cards → 5 slots) by references applies and its Coverage
  impact lists the changed muscles literally; equipment warning text; a
  Program line with `reason_source: "standing_fact"` refused; context and
  exercise search routes; the six-tool list.
- Formal: `formal-verify-progression`'s property suite still passes untouched
  (no change to `progression*.py`).

**Mutation proofs:** accept a `load` field; `slot_create` passes a non-zero
load; Coverage impact attached to every line instead of the last; add an
approve-capable seventh tool.

Gate: `scripts/verify-all` green.

## Out of scope

Cardio Slots (164's slices, then 165 slice 9); loads (never).

## Decided 2026-12-07 (orchestrator, on the implementer's stop-and-report)

- **D-swap.** A `slot_edit` that changes `exercise_id` writes `load=0` and
  clears `increment`, exactly as `core/training/slot_swap.py` does; the old
  exercise's weight never transfers. Its impact says "opens at
  pick-your-weight". Any other `slot_edit` leaves `load` unchanged. The test
  becomes "`slot_edit` leaves `load` unchanged unless the exercise changes",
  plus a test that a swap opens at load 0. The agent's line still never
  carries a load.
- **D-calibration.** The new-Slot impact wording comes from
  `calibration_start` on the copy: no history of (program, exercise) → D2's
  text as written; history → "(opens at pick-your-weight; its first Session
  settles the weight)". D2's "opened by the progression fold" claim is
  withdrawn: every new Slot opens at its own `load = 0` (`create_slot` seeds
  after the newest Session).

## Comments

**2026-12-07 — accepted by the orchestrator at `003c185`.** Implementer's
`verify-all` PASS 52 steps (`.verify-runs/verify-all-2026-12-07T11-05-55Z.txt`,
final tree). Re-verified: full pytest `5041 passed, 19 skipped`, ruff clean;
`core/training/` untouched (property suite 8 passed per implementer); mutants
re-run by hand — drop the load guard (4 red), a swap keeps its load
(`test_a_swap_opens_at_load_zero` red) — each restored.

Departures accepted: history payloads moved to `history_payloads.py`;
`equipment` is a top-level context key; Coverage figures are Fraction-formatted
strings; "Coverage: unchanged." when nothing moves; Slot lines name their Card;
an unavailable exercise warns "you marked X unavailable"; a no-op edit is
refused; `program_edit` cannot clear a habit link; reorder ids are plain ints;
`history_source_problem` renamed `source_problem`.
