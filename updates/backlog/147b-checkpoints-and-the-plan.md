# 147b — Checkpoints, and planning a Goal into months

Status: backlog
Parent: [147](147-make-the-gym-commitment-loud.md) (grilling outcome, decisions 2–6)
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
