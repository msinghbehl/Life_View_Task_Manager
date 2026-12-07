# 139 — bug: a calibration session earns a jump from zero, and two weeks to settle

Status: shipped on branch `gym-opengym-ideas` (8ea0565), 2026-11-09. Verified by the orchestrator: mutant (a) fails 10 of 15 tests and reproduces 0/40/5/5/15 lb on the live copy; restored, the live copy opens at 35/140/35/17.5/100/100/40/0/0.
Batch: first live gym session feedback (137–143)
Found by: running the branch's fold against a copy of the live DB after the
user's first session (2026-11-09).

## What is wrong

The first session of a new Program has every `prescribed_set.load = 0`
(ticket 112's ramp-in: "pick your weight"). `_progress_for_prescribed_set`
reads **reps only** and adds the jump to the frozen `prescribed_set.load`. So
any exercise whose sets all reached `rep_hi` "progresses" from 0, and with
129 on this branch the next Session **opens** at that number. On the live
data:

| Exercise | Lifted 2026-11-09 (reps × lb) | Branch opens next at |
|---|---|---|
| Lying Leg Curls | 12 × 120, 12 × 140 | **40 lb** |
| Dumbbell Bench Press | 14 × 27.5, 12 × 35 | **5 lb** |
| Arnold Dumbbell Press | 12 × 12.5, 12 × 17.5 | **5 lb** |
| Seated Cable Rows | 20 × 60, 12 × 100 | **15 lb** |

`main` (what is live) has no 129, so the user has not been hit yet.

## What the user decided (2026-11-09)

> have the next session open at heaviest weight where i hit the rep range and
> then let's calibrate on the data for two weeks of me doing these exercises

So each exercise gets a **two-week calibration window**. Inside it, the
fold never jumps; it settles the weight. After it, double progression runs
from the settled weight.

# Implementation spec

## Decisions

- **D1. The window is a fold, never stored.** For a Program and an
  `exercise_id`: `calibration_start` = the earliest `occurred_on` of a
  finished, live Session of that Program that has at least one live
  `logged_set` on a `prescribed_set` for that exercise. A Session is a
  **calibration session** for that exercise iff its `occurred_on <
  calibration_start + CALIBRATION_DAYS`, with `CALIBRATION_DAYS = 14`. Keyed
  on `exercise_id` across the Program's Cards, because "two weeks of me doing
  these exercises" is about the movement, not the Card. An exercise swapped in
  later starts its own window from its own first session.
  ⚠️ The open Session being logged right now is not finished, so it does
  not start a window. Its own "calibrating" label (D6) asks "would this
  Session be inside the window", taking `calibration_start` as this
  Session's own date when no finished one exists yet.

- **D2. A calibration session's verdict settles a weight, never a jump.**
  Over the live sets of that `prescribed_set` (its own `rep_lo`/`rep_hi`):
  1. some sets in range (`rep_lo ≤ reps ≤ rep_hi`) → the **heaviest load
     among the in-range sets** (the user's rule, verbatim);
  2. else some sets above `rep_hi` → the heaviest load lifted (under-loaded;
     the heaviest is the best floor known);
  3. else (every set below `rep_lo`) → the lightest load lifted
     (over-loaded);
  4. no live sets → the existing `no_data` hold.

  Returns `status: "calibrating"`, `increments: 0`, `next_load` = that load,
  rep range unchanged, `reason` ∈ `in_range` / `above_range` /
  `below_range` / `no_data`. Never `needs_increment` inside the window, since
  no jump is being asked for. Expected on the live data: Goblet Squat 35 lb
  (until the 120 lb set is corrected via 140/141), Leg Curls 140, Bench 35,
  Arnold 17.5, Rows 100, Pulldown 100, Pushdown 40, Calf Raises 0, Leg
  Raise 0.

- **D3. Never jump from a load nobody lifted.** Outside the window, a
  session whose `prescribed_set.load == 0` while some live set has
  `load > 0` (a Slot hand-set back to 0, or a new exercise) is judged by
  D2, not the double-progression rule. This is the invariant the bug broke.
  It is stated as one sentence in `progression.py`'s module docstring.

- **D4. Calibration sessions are not stalls.** `stall` (and so
  `deload_candidate`) counts only sessions that are not calibration
  sessions for that exercise. A settling weight is not a held one.

- **D5. Everything else is unchanged.** 129's seeding
  (`seeded_after_session_id`, a hand edit wins) applies as-is. The fold
  just returns a different verdict. `progress_from_log` in
  `progression_rule.py` stays the post-window rule. Calibration is a separate
  function (a new `core/training/calibration.py` if it keeps both files
  under 300 lines; check `tests/test_file_size_budget.py`).

- **D6. The response says so.** `progress_for_slot`, `session_progression`
  and `GET /sessions/{id}/progression` carry `calibrating_until`: the ISO
  date the window ends for that exercise, or `null` once past it. The TS
  `ExerciseProgression` type gains `status: 'calibrating'` and
  `calibrating_until: string | null`. Grep every consumer of `status`
  (Block Review, `ExerciseBlock`, `SessionFinished`, the bot's finish
  receipt in `bot_ops/`) and make each handle `calibrating` explicitly. Never
  fall through a `default`. UI copy for the label lives in 141.

## Tests (write first, watch each fail on the current code)

- The live-data table above as a fixture: one finished session with exactly
  those sets, then `next_prescription` per Slot gives D2's expected loads.
  This test fails on the branch today with 40/5/5/15.
- Window boundary: an exercise first done on day 0 is calibrating for a
  session on day 13 and not on day 14.
- After the window: a session at the settled load with every set at `rep_hi`
  gives a normal +1/+2 jump from the settled load.
- D3: outside the window, prescribed 0 with lifted loads settles, never jumps.
- D4: two calibration sessions in a row are not a stall.
- The window is per exercise across Cards: the same exercise on Card A then
  Card B shares one window.
- A hand edit after a calibration session still wins (129's behaviour).

**Mutation proof (the orchestrator re-runs these):** (a) restore "add the
jump to `prescribed_set.load`" and the live-data test fails; (b) `<=` for
`<` at the window boundary and the boundary test fails; (c) "last set's
load" in place of "heaviest in-range" and the table test fails; (d) drop D4
and the stall test fails.

## Out of scope

- A calibration summary at the end of the two weeks (worth its own ticket
  once two weeks of data exist).
- Bodyweight exercises at load 0 (Hanging Leg Raise, the user's Standing
  Calf Raises): D2 returns 0 for them, unchanged. Whether a `machine` calf
  raise logged at 0 lb should ask for an increment after the window is
  noted for the user, not decided here.
- Per-set RIR (140). This ticket reads RIR the way the branch does today.
