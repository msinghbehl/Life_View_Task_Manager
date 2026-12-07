# 150 — Swap a Slot's exercise for good, including the Session you swapped in

Status: shipped (awaiting acceptance)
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

# Proof

**Built.** `core/training/slot_swap.py` `swap_exercise(conn, session_id,
prescribed_set_id, exercise_id, *, today)` and `POST /sessions/{id}/swap`
(`{prescribed_set_id, exercise_id}` only, both typed `Any` so a JSON `true`
reaches the refusal; answers `{slot_id, prescribed_set_id, exercise_id}`;
409 `SwapConflict` for a live logged set, the new exercise already on the
Card, or no single live Slot backing the set; 400 for retired, unknown, same
or non-int; 404 for an unknown Session). The route lives in
`api_routes/training_session_correction.py`, so `api.py` (pinned) does not
grow. Web: a `Swap` tool in an exercise block's header while it has no live
sets, on the open Session and on `/train/sessions/:id`
(`SwapExerciseTool.tsx`, `SwapExerciseSheet.tsx`, `lib/slotSwapApi.ts`,
`hooks/useSlotSwap.ts`). Long exercise names now wrap instead of clipping.

**D3, the seed floor.** `seed_floor = session_id - 1`, passed to
`edit_slot`: the swapped Session and nothing older counts. The Block
Review's `_SEED_FLOOR_SQL` would not do: with no open Session it is
`MAX(id)`, which on session 2 excludes session 2 itself.

**Mutation proof** (each applied by exact edit, file checked changed, then
restored):

| Mutant | Fails |
|---|---|
| drop `seed_floor=session_id - 1` | 5: both `test_slot_and_prescribed_set_change_and_nothing_else`, `test_sets_backfilled_after_a_swap_open_the_next_session`, `test_sets_logged_after_a_swap_on_an_open_session_count_once_it_finishes`, `test_history_is_per_card` |
| `if lifted:` → `if False:` | 4: both `test_a_prescribed_set_with_a_live_logged_set`, `test_a_backfilled_set_counts_as_lifted`, `test_a_lifted_set_is_a_409` |
| retired check → `if False:` | `test_a_soft_deleted_exercise`, `test_a_retired_exercise_is_a_400` |
| same-exercise check → `if False:` | `test_the_same_exercise`, API `already Press` case |
| Card-already-has check → `if False and ...` | `test_an_exercise_the_card_already_has`, API `already has Curl` case |
| `on_correction` never | `test_a_finished_session_routes_on_correction` |
| `on_correction` always | `test_an_open_session_does_not` |
| `with conn:` → `if True:` | `test_the_two_writes_are_one_transaction` |
| Swap on every block (`ExerciseBlock`, `FinishedSessionPage`) | Playwright: both `Swap shows only on a block with no live sets` tests |

**Live copy** (`sqlite3 -readonly ... ".backup"`, migrated 41 → 42, four
swaps on session 2 through `swap_exercise`, 12 sets through `backfill_set`;
"0-1" recorded as effort 1; chin-up set 2 skipped). Next Card B
prescription:

| Slot | Before | After |
|---|---|---|
| 10 Leg Press | 2×8-10 @160 calibrating | @220 calibrating |
| 12 Machine Bench Press → Incline Dumbbell Press | @0 | @45 calibrating |
| 13 Cable Shoulder Press → Dumbbell Shoulder Press | @0 | @25 calibrating |
| 14 Bent Over Two-Dumbbell Row → Seated Cable Rows | @0 | @130 calibrating |
| 15 Pullups → Chin-Up | 2×6-10 @0 | @0 (bodyweight) calibrating |
| 16 Dumbbell Bicep Curl | @0 | @25 calibrating |
| 11, 17, 18 | @0 | @0, unchanged |

All 18 Card A and Card C slots identical before and after. With the seed
floor dropped, the same run reads slots 12–15 as `@0 hold`: session 2
ignored.

**Real server** (`train-swap`, light, dark, iPhone SE): swap on a finished
Session (Correction banner) and on an open one; each diffs every `slot`,
`prescribed_set` and `logged_set` cell and allows only the Slot's
`exercise_id`/`load`/`increment`/`seeded_after_session_id` and that
Session's `prescribed_set.exercise_id`. The 24×24 probe ran on every step.

**Runs.** pytest 4291 passed, 1 xfailed (the known backfill-peaks
finding); ruff clean; `tsc -b` clean; oxlint exit 0 (one pre-existing
warning in `ui/Sheet.tsx`); full Playwright 1056 passed, 4 skipped;
`tests/formal` 5 passed, 1 xfailed; `privacy_scan.py --upstream main`
clean. Training visual baselines regenerated to show the `Swap` tool.

**Open decision.** D2 changes only `prescribed_set.exercise_id`, so a
finished Session swapped with no sets added afterwards opens the next one at
the old exercise's frozen load (measured: Slot 0, next opens at 135 lb from a
135 lb Machine Bench). Setting that row's `load` to 0 in the same swap would
close it. Not hit by the live swap, where every Card B load is 0.
