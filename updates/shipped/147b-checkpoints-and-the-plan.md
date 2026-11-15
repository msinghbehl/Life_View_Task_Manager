# 147b — Checkpoints, and planning a Goal into months

Status: shipped
Parent: [147](../backlog/147-make-the-gym-commitment-loud.md) (grilling outcome, decisions 2–6)
Decisions: [LVTM-0038](../../docs/adr/0038-a-goal-may-serve-one-goal.md)
(read its 2026-11-14 amendment), [LVTM-0039](../../docs/adr/0039-a-gain-beats-the-three-week-best.md)
Glossary: **Checkpoint**, **Gain**, **Open-ended Goal** ("converts to a
Dated Goal the moment a date becomes decidable") in `CONTEXT.md`
Builds on: 147a (`core/training/gain.py`)

## Why

The user's physique Goal is open-ended with no measure. The plan, decided
2026-11-14: on **Dec 1** they weigh in and set it up: a date (**2027-04-30**),
a weight measure starting at that morning's weight, an end weight, and
**monthly Checkpoints** (weight and strength) at each month end. The
weight-loss Goal ends Nov 30 by the user's own answer; nothing here touches
it.

# Implementation spec

## Decisions

- **D1. The convert act.** New core function (e.g. `core/goals_convert.py`,
  `convert_to_dated(conn, goal_id, *, target_date, unit, measure_kind,
  start_value, target_value)`): an **Open-ended** Goal with **no live
  Readings** becomes Dated, and optionally Measured, in place: same id, same
  links, same history; `review_cadence_days` cleared. Refuse (400) a Dated
  Goal, a Goal with any live Reading, a soft-deleted or closed Goal, a past
  `target_date`, and a degenerate measure (reuse `_validate_measure_fields`;
  `start_value != target_value`). This is the **third** write path to
  `start_value`/`target_value`: per CLAUDE.md ("a comment that reasons from
  another function's behaviour is a tripwire"), update `goals_edit.py`'s
  ⚠️ docstring and `goal_readings.progress`'s prose to name every path.
  Check the Overdue scanner, reviews and the bot's Measured-Goal list read
  the converted row correctly (it should simply look like any Dated
  Measured Goal from then on).
- **D2. `goal_checkpoint`, its own table** (next migration number,
  `INTEGER PRIMARY KEY AUTOINCREMENT`, soft delete + `_live` view):
  `goal_id` (FK, a Dated Goal), `kind` (`CHECK (kind IN ('weight',
  'strength'))`), `due_on` (date), `target_value` (scaled int, required for
  `weight`, NULL for `strength`, enforced by CHECK), `created_at`,
  `deleted_at`. At most one live Checkpoint per `(goal_id, kind, due_on)`.
  `due_on` must fall on or before the Goal's `target_date`. No Readings, no
  Overdue, no Extend, no review: nothing in the Goal machinery reads this
  table (add a test that the Overdue scan and the classifier's Measured-Goal
  list never return a Checkpoint).
- **D3. The plan act, one transaction.** `plan_goal(conn, goal_id, *, today,
  target_date, start_value, target_value, weight_targets)`: convert (D1)
  with `unit=POUNDS`, `measure_kind=level`, `start_value`; write the first
  Reading (`start_value`, `occurred_on=today`, source web); create one
  `weight` and one `strength` Checkpoint per month end from `today`'s month
  through `target_date` (the last one **on** `target_date`), with the
  weight targets the caller sends (D5 proposes them; the server validates
  count, order and that the last equals `target_value`). Any refusal rolls
  everything back. Route: `POST /goals/{id}/plan`, whitelisted body, every
  field typed `Any` so the refusal speaks (CLAUDE.md, ticket 32).
- **D4. Folds, nothing stored** (LVTM-0006):
  - **Weight Checkpoint.** Window: from the previous Checkpoint's `due_on`
    (or the plan's first Reading date) to its own `due_on`. `current` = the
    Goal's current Reading (the existing fold). Verdict as of `today`:
    `in_progress` before `due_on`; after, **met** iff the latest live
    Reading on or before `due_on` is at or past the target in the Goal's
    direction (descending when target < start), else **missed**. Also
    return `expected_today`, the straight line from the window's starting
    target (previous Checkpoint's target, or `start_value`) to this target,
    and `behind_by` (positive when the current reading is worse than
    expected). 147c/147d colour from these; no colour logic here.
  - **Strength Checkpoint.** Window: the same month. In scope: 147a's
    in-scope exercises (live Program's live Slots). Met iff no in-scope
    exercise was **missed** (147a D6) on any day of the window; return per
    exercise its last Gain, `gain_due_on`, missed-on dates inside the window,
    and 147a's next-Gain numbers. `in_progress` until `due_on` passes, but
    already **missed** as soon as one exercise misses inside the window
    (a miss cannot be undone).
  - Read route: `GET /goals/{id}/checkpoints?today=` returning both kinds in
    `due_on` order with the fields above, plus which one is **current**
    (the first not yet past).
- **D5. Even split, proposed by the client.** The plan Sheet proposes weight
  targets by splitting `start → target` evenly across the months, rounded to
  0.1 lb (scaled 1), the last exactly the target; every month editable
  before saving. Put the split in one pure function in `web/src/lib/` with
  its own unit-tested cases (and mirror it in Python only if the server
  needs it; it should not).
- **D6. Editing later.** A Checkpoint whose `due_on` has not passed may have
  its weight target edited (`PATCH /checkpoints/{id}`, whitelisted:
  `target_value` only, weight only). After its date it is closed: refused,
  because its verdict is a fold over a finished window. No adding or
  removing single Checkpoints in this ticket.
- **D7. The web.**
  - On an Open-ended Goal's block with no Readings: a **"Plan it"** action
    opening a Sheet: target date, today's weight (start), end weight, the
    proposed month-end weight targets (editable), the matching strength
    Checkpoints listed, and the permanence checkbox wording
    `CreateEntityForm` uses ("I understand the date and measure are
    permanent"). Save is disabled until valid (145's pattern).
  - The Goal block (`web/src/components/area/GoalBlock.tsx`) renders
    Checkpoints inside it (LVTM-0019): the **current** month first and
    larger (days left in the mono face, weight current → target and
    behind/ahead, strength: on-time count, the exercises due soonest with
    days left and their next-Gain numbers), then past months as met/missed
    with their figures, then future months' targets. LVTM-0036's language;
    `--bad` only for a missed verdict.
- **D8. Out of the Goal's progress bar.** The Goal's own progress (start →
  target over its Readings) is unchanged; Checkpoints sit beside it.

## Tests

- pytest: convert (every refusal; links and history survive; the converted
  Goal then behaves as a Dated Measured Goal in Overdue/progress);
  `goal_checkpoint` constraints; `plan_goal` atomicity (a bad month count
  leaves the Goal open-ended with no Reading); weight verdicts (met, missed,
  in progress, descending direction, a Reading after `due_on` does not
  count); strength verdicts over a 147a fixture (one miss in the window
  makes the month missed even if a Gain follows); `behind_by`;
  Checkpoints are invisible to the Overdue scan and the classifier list.
- Web: the split function's cases (215.0 → 185.0 over 5 months; a target
  above the start; rounding so the last month equals the target exactly);
  Playwright (MSW) for the Plan Sheet and the block's render, light and
  dark; visual baselines for the block at 320 and 390 px.
- verify-lifeview: new journey `goal-plan.mjs` (honours
  `LV_DEVICE`/`LV_SCHEME`): plan a seeded open-ended Goal, assert the DB
  (converted row, first Reading, 2 × N Checkpoints), then log sets and
  Readings and see the block's current month change.
- **Live-copy proof** (scratch `.backup` only): plan the physique Goal on
  the copy as if today were 2026-12-01 at the latest weigh-in, end
  2027-04-30, end weight 185.0; print the Checkpoints fold. Then confirm
  the Gym Habit and the Calories/Protein Allowances are still linked to it.
- **Mutation proofs:** let convert accept a Goal with a Reading; let
  `plan_goal` commit partially; judge a weight Checkpoint with a Reading
  after its date; let a later Gain un-miss a strength month; let the Overdue
  scan see Checkpoints.
- `scripts/verify-all` green, its summary file cited.

## Out of scope

- Today's block (147c), the Countdown and its switch (147d).
- Adding/removing single Checkpoints; non-weight measures for the plan.

# Shipped — 2026-11-15

## What changed

- **Migration `0044_goal_checkpoint.sql`** (D2): `goal_checkpoint`
  (`AUTOINCREMENT`, `kind` CHECK `weight|strength`, `due_on` GLOB-checked,
  `target_value` required for weight and NULL for strength by CHECK, soft
  delete), a partial unique index on live `(goal_id, kind, due_on)`, and
  `goal_checkpoint_live`. Append-only: a new table, nothing else touched.
- **`core/goals_convert.py`** (D1): `convert_to_dated(conn, goal_id, *,
  target_date, today, unit=None, measure_kind=None, start_value=None,
  target_value=None)`. Refuses a Dated, soft-deleted or settled Goal, any live
  Reading, a past `target_date`, and a degenerate or partial measure
  (`_validate_measure_fields`). It replaces the old
  `core.goal_extensions.convert_to_dated`, which had no route, refused no
  Reading and no past date; its four test callers moved to the new one and it
  was deleted. `goals_edit.py`'s ⚠️ docstring and `goal_readings.progress`'s
  comment now name all three write paths to `start_value`/`target_value`.
- **`core/goal_plan.py`** (D3): `plan_goal` converts (POUNDS, level), writes
  the first Reading (source web) and one weight + one strength Checkpoint per
  month end (`core/goal_checkpoints.month_ends`), with one commit at the end
  and a rollback on any refusal. `add_reading` gained a
  `add_reading_without_commit` twin for this.
- **`core/goal_checkpoints.py`**: inserts (a live Dated Goal, `due_on` by its
  date, weight only on a measured Goal), `live_checkpoints`, the weight-target
  rule (each month moves from start toward target, flat allowed, last equals
  target) and D6's `edit_checkpoint_target`.
- **`core/goal_checkpoint_folds.py`** (D4, weight) and
  **`core/training/checkpoint_strength.py`** (D4, strength): pure folds.
  `GET /goals/{id}/checkpoints?today=` returns both kinds in `due_on` order
  with `current`, `editable`, `window_start` and the D4 figures.
- **Routes** (`api_routes/goal_checkpoints.py`, mounted under `/goals` by
  `goals_overdue.py`; `api.py` untouched): `POST /goals/{id}/plan`,
  `GET /goals/{id}/checkpoints`, `PATCH /goals/{id}/checkpoints/{checkpoint_id}`.
  Bodies are `extra="forbid"` with every field `Any`.
- **Web**: `lib/checkpointPlan.ts` (D5's `splitTargets`, `monthEnds`
  mirroring the server, `buildPlan` gating Save), `lib/checkpointsApi.ts`,
  `components/area/PlanGoalSheet.tsx` ("Plan it"), and
  `components/area/GoalCheckpoints.tsx` + `checkpoints.css` inside
  `GoalBlock` (D7/D8: under the Goal's own progress, never replacing it).
- **verify-lifeview**: journey `goal-plan.mjs`; the Area page feature map,
  SKILL.md and the map index list it.

## Choices the spec left open

- **`today` on convert.** D1's signature has no `today`, but refusing "a past
  `target_date`" needs one; it is a keyword argument. A target date of today
  is allowed.
- **A measured Open-ended Goal with no live Reading may take a new measure.**
  D1 refuses only on a live Reading; with none there is nothing to re-read.
  A voided Reading does not block.
- **The PATCH route is nested,** `/goals/{goal_id}/checkpoints/{id}`, not D6's
  `/checkpoints/{id}`: `api.py` is pinned and a new top-level router needs two
  lines there, while `/goals` already mounts sub-routers (as `goal_links`
  does). Nesting also proves the Checkpoint belongs to the Goal.
- **"After `due_on`"** is `today > due_on`. On its own date a Checkpoint is
  still in progress, still current, and still editable: a weigh-in that
  morning still counts.
- **Windows.** The first Checkpoint of each kind opens at the Goal's first
  live Reading (the plan's weigh-in). A weight window then opens at the
  previous `due_on` (the line starts there); a strength window at the day
  after it, so no day belongs to two months.
- **`expected_today`** is rounded to the unit's step (Python `round` on an
  exact `Fraction`); `behind_by` is `current - expected` for a descending
  Goal and `expected - current` for an ascending one.
- **`current_value`** is the existing fold (latest live Reading), as D4 says,
  so for a `?today=` in the past it can be newer than `today`. The verdict
  itself reads only Readings on or before `due_on`.
- **Strength scope** is every live, active Program's live Slots, one row per
  exercise (147a's `program_gains`), read as of `min(today, due_on)`. A month
  that has not begun reads no exercises. `missed_on` is the first day of each
  run of missed days in the window; 147a's `gain_due_on` is read at the
  window's start and on each logged day, and is constant between them.
- **Every lift gets a fair 2 weeks from the window's start** (orchestrator,
  2026-11-15, fixing a spec bug the live copy exposed). A lift is missed on
  day d of the window iff d > max(147a's `gain_due_on` as of d, window start
  + 14). A lift overdue before the month opens is not a miss on day one; a
  Gain inside the window restarts the 2 weeks; a lift first logged mid-window
  is due 2 weeks after that log, which the same max already gives. Each lift
  also carries `window_due_on`/`window_missed`, and the block's on-time count
  and days left read those, so they agree with the verdict.
- **The client sends scaled integers** for the plan, and the last month is
  the end weight itself (shown, not editable). A new start, end or date
  re-proposes the split and drops hand edits.
- **No UI for D6's PATCH.** D7 asks for none; the route and its rules exist.

## Tests

- pytest: `tests/test_147b_convert.py` (16), `test_147b_checkpoints.py` (41),
  `test_147b_strength.py` (12), `test_147b_routes.py` (12): 81 new. The fair
  2 weeks fix added `test_a_lift_overdue_before_the_window_gets_two_fair_weeks_from_its_start`
  and `test_a_gain_inside_the_window_restarts_the_two_weeks` (both red on the
  first rule), and `test_a_lift_first_logged_mid_window_is_due_two_weeks_after_its_first_log`
  (green on both rules: a first log inside the window already falls due after
  W + 14; kept as a guard). It replaced the carried-in test and moved two
  expectations from Dec 5 to Dec 16.
  `test_151_four_efforts.py`'s 0043 fixture asserted 0043 was the newest
  migration; it now asserts 0043 is the first one that old DB lacked.
- Web: `checkpoint-plan.spec.ts` (21: split, month ends, `buildPlan`),
  `checkpoints.spec.ts` (6: Plan it scoping, the Sheet's payload, Save gating,
  the block in light and dark, `--bad` only on the missed pill, a carried-in
  lift reading its window due date),
  `checkpoints.visual.spec.ts` (8 baselines: block and Sheet at 320 and 390,
  both themes). `fixtures.ts` mocks `/goals/*/checkpoints` by default.
- Core was drafted before its tests; the split, `buildPlan` and the web specs
  were written first and run red. Every test below was proven by mutation.

## Results

- `.venv/bin/pytest -q`: **4564 passed, 1 xfailed** (the xfail is
  `formal-verify-backfill-peaks`' open finding).
- `ruff check .`: all checks passed. `npx tsc -b`: clean. `npx oxlint`: only
  the existing `Sheet.tsx:37` warning.
- `scripts/privacy_scan.py --upstream main`: nothing found.
- `goal-plan` journey: PASS on `iPhone 13` light and `iPhone SE` dark.
- `scripts/verify-all`: **PASS, 42 steps** (40 before, plus `goal-plan` on
  `iPhone 13` light and `iPhone SE` dark),
  `.verify-runs/verify-all-2026-11-15T19-33-40Z.txt`; after the fair-2-weeks
  fix, **PASS, 42 steps**, `.verify-runs/verify-all-2026-11-15T19-59-20Z.txt`
  (pytest 4566 passed, 1 xfailed).

## Live-copy proof (scratch `.backup`, as of 2026-12-01)

The script refuses a path containing `LifeView/data`, `LifeView-backups` or
ending in `lifeview.db`, and a file that does not exist (checked against the
live path). It finds the Goal by data alone: the live Program's Habit, then
the open-ended Goal linked to it. Names are not printed.

```
gym habit H7; planning G2; latest weigh-in 208.9 lb on 2026-11-15
goal row: kind dated, target_date 2027-04-30, POUNDS, level, start 2089, target 1850, review_cadence_days None
readings: [(2089, '2026-12-01', 'web')]
Checkpoints as of 2026-12-01, current 2026-12-31
  weight   2026-12-31  target 204.1  current 208.9  expected 208.9  behind_by +0.0  in_progress  CURRENT
  strength 2026-12-31  in_progress  CURRENT  24 in scope, 22 judged, on time 22
      (every judged lift: 147a due 2026-11-23 to 11-29, window due 2026-12-15, missed_on [])
  weight   2027-01-31  target 199.3   strength in_progress
  weight   2027-02-28  target 194.6   strength in_progress
  weight   2027-03-31  target 189.8   strength in_progress
  weight   2027-04-30  target 185.0   strength in_progress
links before: [('allowance', 1), ('allowance', 13), ('habit', 6), ('habit', 7), ('habit', 9)]
links after:  [('allowance', 1), ('allowance', 13), ('habit', 6), ('habit', 7), ('habit', 9)]
```

Allowance 1 is the calorie Cap (CALORIES) and 13 the protein Floor (GRAMS);
Habit 7 is the Program's Habit. All survive the plan. The first run, before
the fair-2-weeks fix, read December's strength month **missed on Dec 1**: the
copy's gym log ends Nov 15, so every judged lift was already past its 147a
due date. It now reads `in_progress`, each lift due by Dec 15.

## Mutation proofs

Each mutant applied by exact string edit, the targets run, the original bytes
written back and the checksum compared. Python targets: the four 147b files,
`test_goal_extensions`, `test_goal_reviews`, `test_goal_readings`,
`test_api_edit`. Web mutants type-check (`tsc -b`) before running
`checkpoint-plan` and `checkpoints.spec`.

| Mutant | Side | Red tests |
|---|---|---|
| M1 convert accepts a Goal with a live Reading | spec | `test_refuses_a_goal_with_a_live_reading` |
| M2 `plan_goal` commits after the convert | spec | 7: `test_a_refused_plan_leaves_the_goal_open_ended_with_no_reading[*]` (all 6), `test_plan_refuses_in_words_and_writes_nothing[wrong-count]` |
| M3 a weight verdict reads Readings after its date | spec | `test_a_reading_after_the_date_does_not_count` |
| M4 a later Gain un-misses a strength month | spec | `test_one_miss_in_the_month_misses_it_even_though_a_gain_follows`, `test_every_exercise_is_judged_and_one_miss_is_enough`, `test_the_plans_strength_months_chain_and_a_future_month_reads_nothing` |
| M5 the Overdue scan sees Checkpoints | spec | `test_checkpoints_are_invisible_to_the_overdue_scan_and_the_classifier` |
| M6 a voided Reading blocks the convert | over | `test_a_voided_reading_does_not_block_the_convert` |
| M7 judged on its own due day | over | `test_in_progress_until_the_due_date_has_passed` |
| M8 reaching the target exactly is not met | over | `test_met_when_the_last_reading_by_the_date_is_at_or_under_the_target`, `test_ascending_direction` |
| M9 a lift is missed on its due day | over | 5: `test_in_progress_until_the_first_miss_then_missed_before_the_date`, `test_one_miss_in_the_month_…`, `test_a_miss_carried_in_…`, `test_every_exercise_…`, `test_one_run_of_missed_days_…` |
| M10 a strength month starts on the previous due day | over | `test_the_plans_strength_months_chain_…` |
| M11 the last Checkpoint lands on the month end | over | `test_month_ends[mid-month-end]`, `test_month_ends[same-month]` |
| M12 every month's line starts at `start_value` | over | `test_a_later_month_starts_its_line_at_the_previous_target` |
| M13 `behind_by` ignores direction | over | `test_behind_by_on_an_ascending_goal` |
| M14 a closed target may be edited | over | `test_an_edit_is_refused[closed]`, `test_patch_edits_an_open_weight_target_and_refuses_the_rest` |
| M15 convert refuses a target date of today | over | `test_refuses_a_past_target_date_but_allows_today` |
| M16 a flat month is refused | over | `test_a_flat_month_is_allowed` |
| M17 an inactive Program's lifts are in scope | over | `test_only_a_live_active_programs_exercises_are_in_scope` |
| M18 plan writes no first Reading | over | 4: `test_plan_converts_…`, `test_expected_today_…`, `test_behind_by_on_an_ascending_goal`, `test_the_plans_strength_months_chain_…` |
| M19 the PATCH accepts a no-op | over | `test_an_edit_is_refused[no-op]`, `test_patch_edits_…` |
| W1 a half rounds toward +∞ | over | `splitTargets › a half rounds away from the start in both directions` |
| W2 months floored | over | that, and `splitTargets › rounds each month to 0.1 lb …` |
| W3 Save without the checkbox | spec | `buildPlan … › refuses unacknowledged`, `the Sheet proposes an even split, keeps a hand edit, and sends scaled integers` |
| W4 Plan it ignores Readings | spec | `Plan it is offered only on an active Open-ended Goal with no Readings` |
| W5 a met pill painted `--bad` | over | `the planned Goal renders its months inside its block, light` and `, dark` |
| W6 `monthEnds`' last is the month end | over | 3 `monthEnds mirrors core.goal_checkpoints.month_ends › …` cases |
| N1 drop the window's 14-day floor | fix | 4: `test_a_lift_overdue_before_the_window_gets_two_fair_weeks_from_its_start`, `test_a_gain_inside_the_window_restarts_the_two_weeks`, `test_every_exercise_is_judged_and_one_miss_is_enough`, `test_one_run_of_missed_days_across_a_session_without_a_gain_is_one_date` |
| N2 floor at W + 13 | fix | 3: `test_a_lift_overdue_before_…`, `test_every_exercise_…`, `test_one_run_of_missed_days_…` |
| N3 floor at W + 15 | fix | the same 3 |
| N4 `window_missed` reads 147a's `missed` | fix | `test_a_lift_overdue_before_the_window_gets_two_fair_weeks_from_its_start` |
| W8 the block's lift row reads 147a's `missed` | fix | `a lift overdue before the month opens reads its window due date, not missed` |
| W9 the on-time count reads 147a's `missed` | fix | the same |
| W7 a month may move away from the end weight | spec | `buildPlan … › refuses a month moving away`, `Save stays disabled, and says why, …` |

W7's first form (`>= -1000`) still refused the test's step and stayed green; it
was too weak to change behaviour, and the run above is the clause neutered
(`* 0`), which type-checks. Removing the clause outright failed `tsc` (an
unread variable), so it was not used.

## Open questions

- **The Gym Habit's completion receipt will ask for a weight.** The Goal it
  serves is now Measured, and `measured_goals_awaiting_reading` prompts for
  every Measured Goal a completed Habit serves. Until the weight-loss Goal
  closes, the classifier also lists two POUNDS Goals.
- **Pre-existing, not touched:** at `iPhone SE` width the measured block's
  `.goal-ends` line runs past the panel edge (`goal-plan` evidence step 4).
