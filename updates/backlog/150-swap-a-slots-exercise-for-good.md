# 150 — Swap a Slot's exercise for good, including the Session you swapped in

Status: backlog
Batch: second live gym session feedback (148–151)
Found by: the user, 2026-11-12. Card B prescribed four exercises the user did
something else for, and wants the change to stick.
Blocked by: 149 (re-entering today's sets uses its Backfill).

## Why

| Card B slot | Planned (live exercise id) | Done 2026-11-12, for good |
|---|---|---|
| 12 | Machine Bench Press (316) | Incline Dumbbell Press (235) |
| 13 | Cable Shoulder Press (99) | Dumbbell Shoulder Press (173) |
| 14 | Bent Over Two-Dumbbell Row (61) | Seated Cable Rows (422) |
| 15 | Pullups (387) | Chin-Up (109) |

User decision: **change Card B for good**. Today's sets are logged under the
new exercises. There is **no web UI** that changes a Slot's exercise today:
`PATCH /slots/{id}` accepts `exercise_id`, but the web only ever sends
`increment` (`trainingApi.editSlotIncrement`). The Program was seeded by
migration `0040`. Config belongs in the web UI (LVTM-0009).

# Implementation spec

## Decisions

- **D1. One act: "Swap exercise".** Offered on an exercise block whose
  prescribed set has **no live logged sets**, in an open Session and on
  `FinishedSessionPage`. It opens a searchable picker over the exercise
  catalogue (`GET /exercises` or whatever `training_exercises.py` serves;
  hide unavailable ones per `exercise_availability`). The sheet says what it
  will do, in full, before the user confirms: "From now on Card B does
  Chin-Up instead of Pullups. This session's slot becomes Chin-Up too.
  It starts a fresh 2-week calibration." For a finished Session it carries
  the **Correction** tag (*the past was different*: a different exercise was
  done).
- **D2. Two writes, one route.** A new core function (and one route) that,
  in one transaction: (a) edits the live Slot backing `(card_id,
  exercise_id)` to the new exercise, with `load = 0` and `increment = NULL`
  (the old exercise's jump size and weight don't transfer); (b) corrects this
  Session's `prescribed_set.exercise_id` to the new exercise; (c) routes
  `on_correction` when the Session is finished. It **refuses** when the
  prescribed set has any live logged set (re-labelling lifted sets as a
  different exercise rewrites history), when the new exercise is
  soft-deleted, when it equals the old one, or when the Card already has a
  live Slot for the new exercise.
- **D3. ⚠️ The re-seed floor must keep this Session.** `edit_slot` re-seeds
  the Slot past `MAX(session.id)` on any prescription write (ticket 129 D9),
  so a swap made on session 2 would make the Slot ignore session 2, and the
  sets backfilled under the new exercise would never reach the next
  prescription. Pass `seed_floor` = the id just before the Session being
  swapped (the same move `block_review_diff.apply_program_diff` makes).
  Prove it with the live-copy scenario below, not just a unit test.
- **D4. History is per `(card_id, exercise_id)`.** Card A already has Seated
  Cable Rows (slot 5). Card B's row reads only Card B Sessions (that is how
  `_recent_finished_prescribed_sets_for_slot` resolves it); say so in the
  sheet if it matters, change nothing about it.

## Acceptance

- pytest: the four refusals; the Slot and the prescribed set both change;
  `on_correction` only for a finished Session (spy on the calling module);
  after swap + a backfilled set, `next_prescription` for the Card reads the
  backfilled set (calibrating, opens at what was lifted). **Mutation proof:**
  drop `seed_floor` and watch that last test fail.
- Playwright (MSW, server-shaped fixtures): Swap appears only on blocks with
  no live sets; the confirm sheet names old, new and the calibration line.
- **Live-copy proof (scratch only, never the live DB):** on a `.backup` copy
  of the live DB, apply the four swaps to session 2, backfill the user's
  sets (table in `PLAN.md`), then print the next Card B prescription. Expect
  every swapped slot `calibrating` at the heaviest load that hit its range,
  Leg Press at 220 lb, and Card A/C predictions unchanged
  (`scratchpad/predict.py` pattern).
- Real server: swap on an open Session and on a finished one; DB shows the
  Slot, the prescribed set, and nothing else changed.
