# 147a — The Gain, and a Stall that reads it

Status: shipped
Parent: [147](../backlog/147-make-the-gym-commitment-loud.md) (grilling outcome, decisions 6–8)
Decision: [LVTM-0039](../../docs/adr/0039-a-gain-beats-the-three-week-best.md)
Glossary: **Gain**, **Stall** in `CONTEXT.md`

## Why

The user's standard of progressive overload is *every exercise gains every
2 weeks* (more reps at the same weight, or more weight). 147b's strength
Checkpoints, 147c's Today block and 147d's Countdown all read it. Today the
code has no Gain, and its Stall ("load held twice") calls more reps at the
same weight a stall.

# Implementation spec

## Decisions

- **D1. One new module, `core/training/gain.py`, pure folds over the live
  set log.** No column, no table, nothing stored (LVTM-0006; a Gain is not a
  peak). It never constructs a model client (LVTM-0033).
- **D2. A set's strength.** Per exercise kind:
  - **timed** (`exercises.is_timed`, ticket 155): seconds (`reps`);
  - **bodyweight** (`core/training/bodyweight.py`, ticket 144; the
    exercise as logged, load 0 meaning bodyweight): reps;
  - **weighted**: an uncapped Epley estimate, `load * (1 + reps/30)`, used
    only to compare. Add it beside `epley_e1rm` in `progression_e1rm.py`
    (e.g. `epley_strength`), leaving `epley_e1rm`'s display gate (`None`
    over 10 reps) untouched. Keep it in scaled integers or exact fractions;
    never a float compare that can flip on rounding (LVTM-0007's spirit).
- **D3. The bar.** For a Session S and exercise E: the strongest live logged
  set of E (D2's measure; ties go to the heavier set) in finished **or open**
  Sessions whose `occurred_on` is in the 21 days before S's `occurred_on`
  (`[S − 21 days, S)`), **excluding S itself**, across every Card and
  Program. No such set means **no bar**.
- **D4. A Gain.** A set in S is a Gain over the bar iff:
  - **timed / bodyweight:** its reps (seconds) exceed the bar's;
  - **weighted:** its load ≥ the bar's load, its reps ≥ **3**, and its
    strength (D2) > the bar's strength.
  S **has a Gain on E** iff any of its live sets of E is one. With **no
  bar**, S has no Gain: the first Session of an exercise (or the first after
  a 3-week break) sets the bar, it does not beat one.
  Check against the user's table (bar 100 × 10): 100 × 11 ✓, 105 × 9 ✓,
  105 × 8 ✗, 110 × 7 ✓, 115 × 5 ✓, 120 × 4 ✓, 130 × 3 ✓, 140 × 1 ✗,
  90 × 15 ✗. These are the acceptance test, verbatim.
- **D5. The next Gain, as numbers** (decision 6's "the numbers"). For an
  exercise, from its bar as of `today` (21 days before and including today):
  the fewest reps that would count at the bar's load, and at each of the next
  three loadable steps up (step = the Slot's resolved increment, as the
  progression rule resolves it; for bodyweight/timed, just bar + 1). Return
  plain data, e.g. `[(1000, 11), (1050, 9), (1100, 7), (1150, 5)]`.
- **D6. The 2-week rule, per exercise, as of a date.** `last_gain_on(conn,
  E, today)` = the most recent `occurred_on` of a Session with a Gain on E,
  or `None`. `window_start(conn, E, today)` = `last_gain_on`, else the first
  `occurred_on` E was ever logged. `gain_due_on` = `window_start + 14 days`;
  it is **missed** when `today > gain_due_on`. Exercises in scope are those
  on the live Program's live Slots (a swapped-out exercise drops out).
  Return plain data per exercise; colours and copy belong to 147c/147d.
- **D7. Stall reads Gains** (LVTM-0039). `progression.stall(slot)` becomes:
  the Slot's two most recent finished Sessions (same
  `_recent_finished_prescribed_sets_for_slot`, unchanged) each have **no
  Gain** on the Slot's exercise. Fewer than two finished Sessions is never a
  Stall (unchanged). `deload_candidate` is unchanged in shape (more than one
  stalled Slot). Update the module docstring's rule block, and
  `core/training/block.py`'s and `block_review.py`'s prose if they restate
  the old rule. **The prescription rule (`progress_for_slot`,
  `next_prescription`) does not change at all.**
- **D8. Read surface.** One read route for the later tickets and for a
  check now: `GET /programs/{id}/gains?today=` (or folded into
  `/programs/{id}/next` if that reads more naturally; keep `api.py` from
  growing) returning, per in-scope exercise: name, kind (weighted /
  bodyweight / timed), bar (load, reps, date), last Gain date,
  `gain_due_on`, missed, and D5's next-Gain list. No UI in this ticket.

## Tests

- Unit (`tests/test_147a_gain.py`): D4's table verbatim; bodyweight and
  timed comparisons; the 21-day window edges (a set on day −21 is in, −22
  out; the same Session never counts as its own bar); ties; a voided set is
  never a bar nor a Gain; an open Session's sets count; a 3-week gap means
  the next Session has no bar and no Gain; D5's numbers for 100 × 10 with a
  5 lb step are `[(100,11),(105,9),(110,7),(115,5)]` (scaled ×10).
- Stall: more reps at the same load in each of two Sessions is **not** a
  Stall (it was before; write this test first and watch it fail on the old
  rule); two Sessions with no Gain is; a missed gym week between them does
  not change the answer; `deload_candidate` with two such Slots is true.
- `formal-verify-progression` (`tests/formal/`): add properties that a
  Gain's set is never lighter than its bar, never under 3 reps (weighted),
  and that adding a strictly weaker set to a Session never creates a Gain.
  Run the whole skill.
- **Live-copy proof** (scratch `.backup` only): for Card A/B/C's exercises,
  print bar, last Gain, `gain_due_on`, next Gain numbers as of 2026-11-14.
  Leg Press should read bar 220 × 13 (2026-11-12; it outranks that day's
  160 × 20), no Gain yet (session 2 was its first Session, so it had no
  bar), `gain_due_on` 2026-11-26.
- **Mutation proofs:** drop the 3-rep floor; allow a lighter set; compare
  against the previous Session instead of the 21-day best; let a Session be
  its own bar; revert Stall to "load held twice". Each must turn a named
  test red.
- `scripts/verify-all` green, its summary file cited (CLAUDE.md).

## Out of scope

- Any UI, push or Checkpoint (147b–d).
- Changing what the next Session opens at.

# Shipped — 2026-11-14

## What changed

- **`core/training/gain.py`** (new, pure folds, nothing stored): `Lift`/`Bar`,
  `is_gain`, `bar_before` (D3, `[S − 21, S)`), `bar_as_of` (D5, today
  included), `session_gains`, `next_gain`, `last_gain_on`, `window_start`,
  `gain_due_on`, `program_gains` (D8). No model client is reachable from it
  (guarded by `test_the_gain_module_cannot_reach_a_model`).
- **`core/training/progression_e1rm.py`**: `epley_strength(load, reps)`, an
  exact `Fraction`, uncapped; `epley_e1rm`'s 10-rep display gate untouched.
- **`core/training/progression.py`**: `stall` is now "neither of the Slot's two
  most recent finished Sessions has a Gain" (same
  `_recent_finished_prescribed_sets_for_slot`). `deload_candidate`,
  `progress_for_slot` and `next_prescription` are unchanged. Docstring rule
  block updated. `block.py`/`block_review.py` do not restate the old rule, so
  they are unchanged.
- **`GET /programs/{id}/gains?today=`** in `api_routes/training_progression.py`
  (no change to `api.py`): per in-scope exercise `exercise_id`, `name`, `kind`,
  `bar` (`load`, `reps`, `on`), `last_gain_on`, `gain_due_on`, `missed`,
  `next_gain`. `today` defaults to Pacific today; unknown Program 404s.
- **Docs**: LVTM-0033 gains an "Amended 2026-11-14" note pointing at 0039;
  `formal-verify-progression`'s page gains P6–P8.

## Choices the spec left open

- **A mixed window.** The bar decides how a set is judged, since it is the set
  being beaten: a timed exercise or a bar logged at load 0 compares reps
  (seconds); a loaded bar uses D4's weighted rule. For picking the bar, any
  loaded set outranks any load-0 set. So every Gain is strictly stronger than
  its bar, and a set dominated by another in the same Session can never be the
  only Gain.
- **Same-day Sessions.** D3's `[S − 21 days, S)` is read by date, so another
  Session on S's own day is outside S's bar too.
- **Open Sessions** count for the bar (D3) and for `last_gain_on` (D6); a
  Stall still reads finished Sessions only (D7).
- **Equal bars.** Among sets of equal strength and load the latest is the bar,
  so `bar.on` names the most recent proof.
- **D5's step** comes from the exercise's first live Slot in Card order. A
  `needs_increment` or reps-only resolution (machine/cable with no override)
  returns the bar's load alone, e.g. Leg Press `[(2200, 14)]`, never a guess.
  Seated Cable Rows sits on Card A (override 15 lb) and Card B (none); Card A's
  15 lb is used.
- **`kind` with no bar** falls back to `bodyweight.is_bodyweight(load=0)`.
- **Ticket 139's calibration exemption is gone.** The old Stall skipped a
  `calibrating` verdict; D7 reads Gains whatever the verdict, and the first
  Session of an exercise has no bar, so two equal calibration Sessions now
  stall. `tests/test_139_calibration.py::test_two_calibration_sessions_in_a_row_are_not_a_stall`
  asserted the old rule and is restated as
  `test_calibration_sessions_stall_only_without_a_gain`.

## Tests

- `tests/test_147a_gain.py` (31: D4's table verbatim as 9 cases, plus 22),
  `tests/test_147a_stall.py` (7), `tests/test_147a_gains_route.py` (5).
- `test_more_reps_at_the_same_load_twice_is_not_a_stall` was written first and
  failed on the old rule (4 of the 7 Stall tests were red before the rewire).
- Formal: P6 (a Gain is never lighter than its bar), P7 (3+ reps over a loaded
  bar), P8 (a set weaker than the bar never creates a Gain), against a bar the
  test models from the log with its own literal 21 days. The generator gains a
  2-rep set so P7's floor is reachable.

## Results

- `.venv/bin/pytest -q`: **4484 passed, 1 xfailed** (baseline before the
  change 4438 passed, 1 xfailed; +46 = 43 in the three 147a files and P6–P8).
  The xfail is `formal-verify-backfill-peaks`' open finding, untouched.
- `ruff check .`: all checks passed.
- `formal-verify-progression`: `tests/formal/test_progression_properties.py`
  **8 passed** (P1–P8); `tests/formal` as a whole 8 passed, 1 xfailed.
- `scripts/verify-all`: **PASS, 40 steps**,
  `.verify-runs/verify-all-2026-11-15T08-29-30Z.txt`. Two earlier runs on
  the same tree failed one step each, both in the Growth "Earned & lost"
  chart, which this ticket does not touch: the `dusk-shell-growth` journey
  (iPhone 13 light; the radio's `aria-checked` stayed false after its
  force-click; 2 of 3 solo reruns passed) and
  `web/tests/e2e/growth-monthly.spec.ts:34` (MSW-mocked, so no backend change
  reaches it; it polls February's bar ratio until the bars settle, then reads
  October's height once without polling, so a still-animating bar misses
  541/120). Pre-existing flakes, not fixed here.
- `scripts/privacy_scan.py --upstream main`: nothing found.

## Live-copy proof (scratch `.backup`, as of 2026-11-14)

```
program 1, as of 2026-11-14
exercise                         kind       bar              last gain   due         miss  next gain
Goblet Squat                     weighted   120 x 12 11-09   -           2026-11-23  no    120 x 13, 140 x 7, 160 x 3, 180 x 3
Lying Leg Curls                  weighted   140 x 12 11-09   -           2026-11-23  no    140 x 13, 160 x 7, 180 x 3, 200 x 3
Dumbbell Bench Press             weighted   45 x 10 11-12    2026-11-12  2026-11-26  no    45 x 11, 50 x 7, 55 x 3, 60 x 3
Arnold Dumbbell Press            weighted   17.5 x 12 11-09  -           2026-11-23  no    17.5 x 13, 22.5 x 3, 27.5 x 3, 32.5 x 3
Seated Cable Rows                weighted   130 x 9 11-12    2026-11-12  2026-11-26  no    130 x 10, 145 x 5, 160 x 3, 175 x 3
Close-Grip Front Lat Pulldown    weighted   100 x 9 11-09    -           2026-11-23  no    100 x 10, 115 x 4, 130 x 3, 145 x 3
Triceps Pushdown                 weighted   50 x 9 11-09     -           2026-11-23  no    50 x 10, 60 x 3, 70 x 3, 80 x 3
Standing Calf Raises             bodyweight 0 x 21 11-09     -           2026-11-23  no    0 x 22
Hanging Leg Raise                bodyweight 0 x 8 11-09      -           2026-11-23  no    0 x 9
Leg Press                        weighted   220 x 13 11-12   -           2026-11-26  no    220 x 14
Butt Lift (Bridge)               bodyweight -                -           -           no    -
Dumbbell Shoulder Press          weighted   25 x 11 11-12    -           2026-11-26  no    25 x 12, 30 x 5, 35 x 3, 40 x 3
Pullups                          bodyweight 0 x 4 11-12      -           2026-11-26  no    0 x 5
Dumbbell Bicep Curl              weighted   27.5 x 9 11-12   -           2026-11-26  no    27.5 x 10, 32.5 x 4, 37.5 x 3, 42.5 x 3
Calf Press                       weighted   -                -           -           no    -
Plank                            timed      0 x 43 11-12     -           2026-11-26  no    0 x 44
Hack Squat                       weighted   -                -           -           no    -
Seated Leg Curl                  weighted   -                -           -           no    -
Pushups                          bodyweight -                -           -           no    -
Side Lateral Raise               weighted   -                -           -           no    -
Lying T-Bar Row                  weighted   -                -           -           no    -
Rope Straight-Arm Pulldown       weighted   -                -           -           no    -
Machine Triceps Extension        weighted   -                -           -           no    -
Seated Calf Raise                weighted   -                -           -           no    -
Cable Crunch                     weighted   -                -           -           no    -
```

Session 2 (2026-11-12) has Gains on Dumbbell Bench Press (35 x 13, 45 x 10
over 35 x 12) and Seated Cable Rows (100 x 16, 130 x 9 over 100 x 12); no
other Session has one. No Slot is stalled. **Leg Press reads bar 220 x 13
(2026-11-12, over that day's 160 x 20), no Gain, due 2026-11-26**, as the
spec predicted; its next Gain is `220 x 14` alone because a machine with no
increment override resolves to `needs_increment`. The script refuses a path
containing `LifeView/data` or ending in `lifeview.db` (checked against both)
and opens the copy `mode=ro`.

## Mutation proofs

Each applied by exact string edit to `core/training/gain.py` or
`progression.py`, the targets run, then the original content written back
(checksums compared). Targets: the three 147a files, 139, 129, `test_progression`,
`test_block_review`, `tests/formal/test_progression_properties.py`.

| Mutant | Side | Red tests |
|---|---|---|
| M1 drop the 3-rep floor | spec | 2: `test_p7_a_gain_over_a_loaded_bar_has_three_reps`, `test_the_users_table_against_100_by_10[1400-1-False]` |
| M2 allow a lighter set | spec | 3: `test_p6_a_gain_is_never_lighter_than_its_bar`, `test_the_users_table_against_100_by_10[900-15-False]`, `test_ties_go_to_the_heavier_set` |
| M3 bar = previous Session, not the 21-day best | spec | 4: `test_p6_a_gain_is_never_lighter_than_its_bar`, `test_a_three_week_gap_means_no_bar_and_no_gain`, `test_the_bar_is_the_strongest_set_not_the_last_session`, `test_the_window_is_21_days_and_day_minus_22_is_out` |
| M4 a Session is its own bar | spec | 13: `test_calibration_sessions_stall_only_without_a_gain`, `test_a_session_is_never_its_own_bar`, `test_a_three_week_gap_means_no_bar_and_no_gain`, `test_an_open_sessions_sets_count`, `test_the_bar_is_read_across_programs`, `test_the_two_week_window_opens_at_the_first_log_then_the_last_gain`, `test_ties_go_to_the_heavier_set`, `test_each_exercise_reads_its_bar_last_gain_and_next_numbers`, `test_a_gain_in_either_of_the_last_two_breaks_the_stall`, `test_a_missed_gym_week_between_them_does_not_change_the_answer`, `test_more_reps_at_the_same_load_twice_is_not_a_stall`, `test_two_gaining_slots_are_not_a_deload_candidate`, `TestStall::test_a_progress_session_breaks_the_stall` |
| M5 Stall = load held twice | spec | 5: `test_calibration_sessions_stall_only_without_a_gain`, `test_a_missed_gym_week_between_them_does_not_change_the_answer`, `test_more_reps_at_the_same_load_twice_is_not_a_stall`, `test_two_sessions_without_a_gain_is_a_stall`, `test_two_stalled_slots_are_a_deload_candidate` |
| M6 floor 4 reps (stricter) | extra | 3: `test_a_tie_on_the_estimate_is_not_a_gain`, `test_next_gain_never_asks_for_under_3_reps`, `test_the_users_table_against_100_by_10[1300-3-True]` |
| M7 an equal estimate counts | extra | 11: `test_13_stall_restarts_after_a_hand_edit`, `test_calibration_sessions_stall_only_without_a_gain`, `test_a_tie_on_the_estimate_is_not_a_gain`, `test_the_two_week_window_opens_at_the_first_log_then_the_last_gain`, `test_a_missed_gym_week_between_them_does_not_change_the_answer`, `test_two_sessions_without_a_gain_is_a_stall`, `test_two_stalled_slots_are_a_deload_candidate`, `TestCadenceEitherTriggerEndsTheBlock::test_deload_candidate_ends_the_block_well_before_six_weeks`, `TestDeloadCandidate::test_two_stalled_slots_is_a_deload_candidate`, `TestIncompleteSession::test_two_consecutive_incomplete_sessions_is_a_stall`, `TestStall::test_two_consecutive_holds_is_a_stall` |
| M8 equal reps count (bodyweight/timed) | extra | 3: `test_bodyweight_compares_reps_alone`, `test_timed_compares_seconds_alone`, `test_each_exercise_reads_its_bar_last_gain_and_next_numbers` |
| M9 window 22 days | extra | 3: `test_a_three_week_gap_means_no_bar_and_no_gain`, `test_bar_as_of_today_includes_today`, `test_the_window_is_21_days_and_day_minus_22_is_out` |
| M10 window 20 days | extra | 1: `test_the_window_is_21_days_and_day_minus_22_is_out` |
| M11 strictly heavier required | extra | 12: `test_calibration_sessions_stall_only_without_a_gain`, `test_a_session_is_never_its_own_bar`, `test_a_tie_on_the_estimate_is_not_a_gain`, `test_an_open_sessions_sets_count`, `test_the_bar_is_read_across_programs`, `test_the_two_week_window_opens_at_the_first_log_then_the_last_gain`, `test_the_users_table_against_100_by_10[1000-11-True]`, `test_each_exercise_reads_its_bar_last_gain_and_next_numbers`, `test_a_missed_gym_week_between_them_does_not_change_the_answer`, `test_more_reps_at_the_same_load_twice_is_not_a_stall`, `test_two_gaining_slots_are_not_a_deload_candidate`, `TestStall::test_a_progress_session_breaks_the_stall` |
| M12 voided sets count | extra | 3: `test_p3_a_correction_equals_logging_it_right`, `test_p6_a_gain_is_never_lighter_than_its_bar`, `test_a_voided_set_is_never_a_bar_nor_a_gain` |
| M13 open Sessions excluded | extra | 4: `test_p6_a_gain_is_never_lighter_than_its_bar`, `test_p8_a_set_weaker_than_the_bar_never_creates_a_gain`, `test_an_open_sessions_sets_count`, `test_bar_as_of_today_includes_today` |
| M14 ties go to the lighter set | extra | 1: `test_ties_go_to_the_heavier_set` |
| M15 Stall on one gainless Session of two | extra | 3: `test_calibration_sessions_stall_only_without_a_gain`, `test_a_gain_in_either_of_the_last_two_breaks_the_stall`, `TestStall::test_a_progress_session_breaks_the_stall` |
| M16 next Gain asks one rep too few | extra | 4: `test_next_gain_for_100_by_10_with_a_5_lb_step`, `test_next_gain_never_asks_for_under_3_reps`, `test_next_gain_without_a_known_step_names_the_bars_load_only`, `test_each_exercise_reads_its_bar_last_gain_and_next_numbers` |
| M17 loaded no longer outranks bodyweight | extra | 1: `test_a_loaded_set_outranks_a_bodyweight_one` (first run: 0 red; the fixture's loaded set out-scored 20 reps anyway, so it was changed to 1 lb x 3 and rerun) |
| M18 a 3-week gap keeps the old bar (all-time best) | extra | 2: `test_a_three_week_gap_means_no_bar_and_no_gain`, `test_the_window_is_21_days_and_day_minus_22_is_out` |
