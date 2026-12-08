# 179 — Cardio lines: the agent re-shapes cardio, never a range

Status: ready-for-agent
Batch: goal-shaping agent, slice 9 of [165](../shipped/165-the-goal-shaping-agent.md),
and cardio slice 4 of [164](../backlog/164-design-cardio-is-part-of-training.md).
Builds on [172](172-program-lines.md) (Program lines) and 175–178 (cardio).

## Why

The user wants the agent to build strength, cardio or hybrid Programs by
interview, for example for a visible-abs goal. 172 gave it strength Slots.
This ticket gives it cardio Slots and user-added cardio Exercises, behind the
same gate, and shows the cardio Coverage before and after.

# Implementation spec

## Decisions (orchestrator, under the user's standing go-ahead)

- **D1. Line kinds.** These go in a new `core/change_sets/cardio_payloads.py`,
  with apply and impact tables merged in the way 172 and 173 did it.

  | kind | payload | writer |
  |---|---|---|
  | `cardio_exercise_add` | `name, equipment` | `exercises.add_cardio_exercise` (a create, so referenceable) |
  | `cardio_slot_create` | `card_id (ref), exercise_id (ref), min_lo, min_hi, zone, increment?, notes?` | `cardio_slots.create_cardio_slot` |
  | `cardio_slot_edit` | `cardio_slot_id`, any of `exercise_id, min_lo, min_hi, zone, increment, notes` | `edit_cardio_slot` |
  | `cardio_slot_retire` | `cardio_slot_id` | `delete_cardio_slot` |
  | `cardio_slot_reorder` | `card_id, cardio_slot_ids` | `reorder_cardio_slots` |

- **D2. The range is the progression fold's, except when the agent creates
  a Slot.** That is LVTM-0033 carried over to cardio.
  - A `cardio_slot_create` must state its starting range and Zone, because
    there is no "pick your weight" for minutes. That range is the seed,
    exactly as a person typing it into the Card editor would set it.
  - A `cardio_slot_edit` may change `zone`, `increment`, `notes` or
    `exercise_id`.
  - ⚠️ **A `cardio_slot_edit` that changes `min_lo` or `min_hi` is refused**
    with "the range comes from your Bouts; to start over, retire this Slot
    and create one". A hand re-seed would silently throw away progression
    the user earned.
  - An `exercise_id` swap re-seeds, which is the 175 seed rule.
  - The impact says "the range resets to the stated seed" whenever a swap or
    a Zone change re-seeds.
- **D3. Impacts.**
  - Plain before → after. A Slot line names its Card, as 172 does.
  - Cardio Coverage before → after is attached to the last line touching
    each Program, beside the muscle Coverage. It is read from
    `audit_cardio` on the copy, for example `Cardio: 75 → 165 planned
    min/week (band 150–300)`.
  - The impact also warns when the equipment is unavailable, as 172 does.
- **D4. Reason sources** are `chat` or `log`, as for Program lines. They go
  in `_SOURCE_RULES`.
- **D5. Context.** Each Program's Cards list their cardio Slots with the
  progressed range (`next_cardio_prescription`). The context also carries
  the logged cardio minutes for 7 days and 30 days, and the band.
  `search_exercises` gains `kind` (default strength), and its MCP tool
  description says so. There is no seventh tool.
- **D6. `instructions.md`.** Add one line saying a hybrid Program mixes
  strength and cardio Slots on a Card, that cardio ranges come from Bouts,
  and that the agent states a seed only on create. Keep the file under 60
  lines by trimming.
- **D7. Carried from 178: the Cardio row's words.** The Coverage Cardio row
  shows `below 150 min`, `in band` or `above 300 min`, using the band's
  current numbers. It never shows the muscle words MV/MEV/MAV. Muscle rows
  are unchanged.

## Tests

- pytest:
  - each kind applies;
  - a `cardio_exercise_add` is referenced by a later `cardio_slot_create`;
  - a range edit is refused;
  - a Zone edit re-seeds and says so;
  - a strength Exercise in a cardio line is refused (the core refusal comes
    through);
  - Coverage before → after on a hybrid fixture, with literal minutes;
  - a `standing_fact` source is refused;
  - context carries the progressed range;
  - `search_exercises(kind="cardio")`.
- The 168 tool-list test still names exactly six tools, none of which
  approves.
- Playwright: the Cardio row words, with visual snapshots regenerated and
  read.

**Mutation proofs:**
1. Accept a `min_lo` edit.
2. Let a cardio line accept a standing-fact source.
3. Read Coverage before the last line, not after.
4. Have the Cardio row show "BELOW MV" again.

Gate: `scripts/verify-all` green; cite the `.verify-runs/` file.

## Out of scope

Apple Health import (164 slice 5). Interleaving cardio among strength Slots.
The 30-day strength weekly-figure question (178 Comments).

## Comments

**2026-12-07 — accepted by the orchestrator at `a4256b7`.** Implementer's
`verify-all` PASS 54 steps on the final tree, first run
(`.verify-runs/verify-all-2026-12-07T20-41-44Z.txt`; pytest 5311 passed / 19
skipped, Playwright 1551). Re-verified by hand: mutant "cardio kinds drop out
of `_SOURCE_RULES`" (5 red), restored; `instructions.md` 59 lines. Coverage
snapshot read: the Cardio row reads "below 150 min".

Departures accepted: impact punctuation; a cardio-only move shows just the
Cardio line; an increment edit reports the next range it moves; `exercise_id`
and `cardio_slot_id` accept `{"line": N}` references; a no-op cardio reorder
is refused (stricter than 172's `slot_reorder`); "maintaining" reads
`below {mev} min` under an overridden band; context band is `{lo, hi}`.

This closes 165's slices 1–9 and 164's slices 1–4 (slice 5, Apple Health,
stays its own later design).
