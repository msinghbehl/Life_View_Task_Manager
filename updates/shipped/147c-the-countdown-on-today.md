# 147c — The Countdown on Today, and the switch that picks its Goal

Status: shipped
Parent: [147](../backlog/147-make-the-gym-commitment-loud.md) (grilling outcome, decisions 10–13)
Decisions: [LVTM-0037](../../docs/adr/0037-the-countdown-is-a-fourth-push.md),
[LVTM-0019](../../docs/adr/0019-a-goal-absorbs-what-serves-it.md) (per surface),
[LVTM-0020](../../docs/adr/0020-today-acts-growth-reviews.md),
[LVTM-0021](../../docs/adr/0021-the-alert-zone-admits-what-nothing-re-announces.md),
[LVTM-0036](../../docs/adr/0036-the-visual-language-is-dusk-glass.md)
Glossary: **Countdown**, **Checkpoint**, **Gain** in `CONTEXT.md`
Builds on: 147a (`core/training/gain.py`), 147b (`goal_checkpoint`, the
Checkpoint folds). 147d (the push) reads this ticket's fold.

## Why

The user wants the commitment loud on screen: a block at the top of Today
with days left (big), the escalation colour, weight, the gym week, Gains due
and eating, absorbing the Gym Habit and the Calories/Protein Allowances on
that surface. The push (147d) says the same thing at 06:00, so the fold that
decides the content and the colour is built once, here.

# Implementation spec

## Decisions

- **D1. The switch: `goal.countdown`.** New migration (next number):
  `ALTER TABLE goal ADD COLUMN countdown INTEGER NOT NULL DEFAULT 0 CHECK
  (countdown IN (0, 1))`. Configuration, not a fold input (LVTM-0024's test:
  `mark(day)` never reads it), so a plain column, edited in place. Only a
  **Dated** Goal may switch it on; refuse on an Open-ended Goal (400, in
  words). Add it to the Goal edit whitelist (`PATCH /entities/goal/{id}`,
  typed `Any`, CLAUDE.md's whitelist rule; a non-bool is a 400). The web
  toggle "Count down every morning" lives on the Goal block / Goal edit
  form.
- **D2. Which Goal: one fold.** `countdown_goal(conn, today)`: the
  soonest-`target_date` live Goal with `countdown = 1`, not Achieved or
  Missed, `target_date >= today` (ties: lower id). An Overdue switched-on
  Goal is not chosen (the Overdue machinery already speaks for it). With
  none, the Countdown does not exist: no block, no push.
- **D3. The Countdown state: one fold, `core/countdown.py`**, returning plain
  data (no colour strings, no copy):
  - `goal` (id, target_date) and the **current Checkpoint** pair (weight and
    strength, 147b) if the Goal has Checkpoints;
  - `days_left`: to the current Checkpoint's `due_on` when there is one,
    else to the Goal's `target_date`; 0 on the day itself;
  - **weight**: current Reading, the current weight Checkpoint's target,
    `expected_today`, `behind_by` (147b); or the Goal's own start → target
    when it has no Checkpoints but is Measured; absent otherwise;
  - **gym week**, for each **Habit linked to the Goal**: done and required
    in its current period, days left in that period (today included),
    `slack = days_left − (required − done)`;
  - **Gains due** (147a): every in-scope exercise that is **missed** or
    whose due date (147b's window due date when there is a current strength
    Checkpoint, else 147a's `gain_due_on`) falls on or before the end of the
    linked gym Habit's current period, soonest first, with its next-Gain
    numbers. That is a period rule, not a tuned day count (LVTM-0021's
    spirit); every such lift is listed, nothing truncated;
  - **eating**, for each **Allowance linked to the Goal**: yesterday's
    verdict (met / breach for a Cap, met / short for a Floor) and today's
    gauge figures, from the existing folds.
- **D4. The colour: one fold beside D3**, `countdown_level(state) ->
  'on_pace' | 'at_risk' | 'missed'` (147 decision 10):
  - **missed** iff a linked Habit's period can no longer be met
    (`slack < 0`), or any listed lift is missed, or the current strength
    Checkpoint is already missed (147b);
  - else **at_risk** iff `behind_by > 0`, or `slack == 0`, or any lift is
    listed in Gains due;
  - else **on_pace**.
  Eating never moves this level (decision 12); it has its own per-line
  verdict.
- **D5. Read route** `GET /countdown?today=` (Pacific today by default)
  returning the state, the level, and the ids it absorbs (`habit_ids`,
  `allowance_ids`), or `null` with 200 when there is no Countdown.
- **D6. Today's block.** First in Today's panel stack, under the stale-data
  and frozen-day banners (they qualify the page's data) and **above** the
  Alert zone (it is not admitted by LVTM-0021's rule and does not claim to
  be: it is the Goal block on this surface). Content: days left as the
  largest figure on the page (mono), the level as colour and a word (green
  `--good` "on pace", amber "at risk", `--bad` "missed": LVTM-0036 keeps
  `--bad` for the real miss), the Checkpoint's month and target, the weight
  line, each linked Habit's week line with its normal tick control
  (reuse `TodayHabitRow`/`HabitTick`, so ticking Gym works here), the Gains
  due list, each linked Allowance's gauge (reuse `AllowanceGaugeRow`) with
  yesterday's verdict, `--bad` on that line only for a breach. A link to the
  Goal's Area page.
- **D7. Absorption, per surface (LVTM-0019).** While the block renders, the
  Habits and Allowances it shows are removed from `CommitmentsByPeriod` and
  appear only inside the block; nothing else on Today changes. Pass the ids
  down from the one `/countdown` read; never recompute the link set in the
  browser.
- **D8. No range, no history.** The block is live (`window=today`); its
  past months live on the Area page (147b).

## Tests

- pytest: switch (whitelist, refusals, open-ended refused); `countdown_goal`
  (soonest, Achieved/Missed/Overdue skipped, none → None); `countdown_state`
  over fixtures for each field; `countdown_level` for every rule and its
  boundary (`slack` −1/0/1, `behind_by` 0 vs 1, a lift due on the period's
  last day vs the day after); eating never changes the level.
- Playwright (MSW): the block renders first with each level's word and
  token, light and dark; Gym ticks from inside the block; absorbed rows are
  gone from the commitments list; no block when `/countdown` is null; visual
  baselines at 320 and 390 px; axe.
- verify-lifeview: new journey `today-countdown.mjs` (honours
  `LV_DEVICE`/`LV_SCHEME`): seed a dated Goal with Checkpoints and a linked
  Habit and Allowance, switch it on, see the block, tick the Habit from it,
  and see the level move from at risk to on pace.
- **Live-copy proof** (scratch `.backup` only): switch on the dated
  weight-loss Goal on the copy (find it by being the live Dated Measured Goal
  in POUNDS; never print or commit its name) and print `/countdown`'s state
  and level as of 2026-11-15.
- **Mutation proofs:** let eating move the level; drop the `slack < 0`
  rule; list lifts by a fixed day count instead of the period; keep absorbed
  rows in the commitments list; let an Open-ended Goal switch on.
- `scripts/verify-all` green, its summary file cited.

## Out of scope

- The push (147d).
- Editing Checkpoints from Today.

# Shipped — 2026-11-15

## What changed

- **Migration `0045_goal_countdown.sql`** (D1): `goal.countdown INTEGER NOT
  NULL DEFAULT 0 CHECK (countdown IN (0, 1))`. Append-only; `goal_live` is
  `SELECT *`, so it gains the column with no change of its own.
- **The switch** (D1): `countdown` is on the Goal whitelist
  (`api_routes/edit_refusals._PLAIN_FIELDS`, owner map) and typed `Any` on
  `EditEntityRequest`. `core.goals_edit.edit_goal` refuses a non-bool ("must be
  true or false", 400, never a 422) and switching an Open-ended Goal on (400,
  in words); switching one off is allowed. `GET /widgets/goal-progress` now
  reports `countdown`.
- **`core/countdown.py`** (D2-D4): `countdown_goal`, `countdown_state` and
  `countdown_level`. **`core/countdown_lines.py`**: the gym week, Gains due
  and eating lines, each read from an existing fold (`current_period`,
  `current_period_progress`, 147a/147b's lift folds, `period_outcomes_for`,
  `remaining`, `current_bound`, `check_breach`).
- **`GET /countdown?today=`** (D5, `api_routes/countdown.py`): the state, its
  `level`, `habit_ids`/`allowance_ids`, or `null` with 200.
- **Web** (D6-D8): `CountdownBlock` + `CountdownLines` + `countdown.css` on
  Today, first in the panel stack under the stale-data and frozen-day banners
  and above the Alert zone. Days left is the largest figure on the page
  (JetBrains Mono, `clamp(60px, 19vw, 76px)`); the level is a word and a token
  (`--good` on pace, `--accent` at risk, `--bad` missed) on a pill and the
  panel's top rule. The linked Habits render through `TodayHabitRow` (so Gym
  ticks here) with their week line, the linked Allowances through
  `AllowanceGaugeRow` with yesterday's verdict (`--bad` for a breach only). The
  Goal's name links to its Area page. `TodayPage` reads `/countdown` once and
  passes the ids to `CommitmentsByPeriod`, which leaves those rows out; the
  commitments wait for that read so an absorbed row never flashes below.
  `CountdownSwitch` ("Count down every morning", `role="switch"`) sits on a
  Dated Goal's block.
- **Small moves:** `checkpoint_strength._in_scope` became `in_scope_exercises`
  and `goal_checkpoint_folds._expected` became `straight_line` (both now have
  a second caller). `GoalCheckpoints`' `daysBetween`/`loadText` moved to
  `lib/liftText.ts` and are shared. `GoalProgressItem`/`LinkedEntity` moved
  from the pinned `lib/types.ts` to `lib/goalTypes.ts` (re-exported); the pin
  dropped 352 → 332.

## Choices the spec left open

- **Mounting `/countdown`.** `api.py` is pinned and a top-level router needs
  two lines there, so the router is included from `api_routes/pauses.py`, the
  nearest prefix-less router, with a ⚠️ comment. The path is exactly D5's.
- **"The linked gym Habit"** is the linked Habit that a live, active Program
  points at (`program.habit_id`). A Goal no gym Habit serves has
  `gains_due: null`, so the weight-loss Goal on the live copy lists no lifts.
  With a gym Habit but no current period, the horizon is today.
- **Lift scope** is 147b's: every live, active Program's live Slots. With a
  current strength Checkpoint the lift's due date and `missed` are 147b's
  window figures (`window_due_on`, `window_missed`); otherwise 147a's.
- **A paused period** (an own pause, a freeze or a rest day overlapping it)
  folds PAUSED, never FAILED (LVTM-0024), so a paused Habit's slack moves
  neither `missed` nor `at_risk`. Unscheduled days (`required == 0`) have no
  slack at all (LVTM-0022).
- **Yesterday's verdict** is the one outcome `period_outcomes_for` gains
  between yesterday and today, so it is exactly the fold's verdict, and `null`
  when no period closed yesterday (a week or month still running). Values:
  `met`, `breach` (Cap), `short` (Floor), `paused`.
- **Weight without Checkpoints** is the Goal's own line from the day its start
  was stated (`min(created_at, first Reading)`) at `start_value` to
  `target_date` at `target_value`, through 147b's `straight_line`, with
  `behind_by` signed the same way.
- **The state carries** `goal.name` and `goal.area_id` (the block's heading
  and its Area link) and `checkpoint: {due_on, weight_target,
  strength_verdict}`; Today's ticks use the browser's `todayIso()`, like the
  rest of Today.
- **No Goal edit form exists** in the web app, so the switch lives on the Goal
  block only.

## Tests

- pytest: `test_147c_switch.py` (12), `test_147c_countdown.py` (22),
  `test_147c_level.py` (23): 57 new. Core was drafted with its tests rather
  than strictly after a red run; every test below was proven by mutation. The
  switch tests were written and run red first.
- Web: `countdown.today.spec.ts` (16 tests, run on chromium, mobile, firefox
  and webkit: 64 passed), written and run red first: no block when `null`,
  each level's word and token in light and dark, first in the stack above the
  Alert zone, days left the largest figure and mono, the block's lines,
  `--bad` only on a breach, absorption, Gym ticking from the block, axe in both
  themes, the switch on a Dated Goal only. `countdown.visual.spec.ts`: 4
  baselines (320 and 390, light and dark). The four `planned-goal` baselines in
  `checkpoints.visual.spec.ts` were regenerated: the switch now sits in that
  block (checked by eye, nothing else moved). `fixtures.ts` mocks `/countdown`
  as `null` by default with a URL predicate: a `**/countdown*` glob also
  caught Vite's own requests for `countdown.css` and `CountdownBlock.tsx`.
- verify-lifeview: `today-countdown.mjs` (honours `LV_DEVICE`/`LV_SCHEME`):
  seeds an open-ended Goal, a daily Habit and a calorie Cap, plans the Goal and
  links both through the API, switches it on from the Area page (DB
  `countdown = 1`), sees the block first on Today with the Habit and Cap
  absorbed, `at risk`, ticks the Habit from the block (one live
  `habit_completion`), and sees `on pace` on the page and on `/countdown`.

## Results

- `.venv/bin/pytest -q`: **4623 passed, 1 xfailed** (4566 before, plus 57;
  the xfail is `formal-verify-backfill-peaks`' open finding).
- `ruff check .`: all checks passed. `npx tsc -b`: clean. `npx oxlint`: only
  the existing `Sheet.tsx:37` warning.
- `scripts/privacy_scan.py --upstream main`: nothing found. Its first run
  caught a fixture Habit name in `test_147c_countdown.py`; renamed.
- `today-countdown` journey: PASS on `iPhone 13` light and `iPhone SE` dark.
- `scripts/verify-all`: **PASS, 44 steps** (42 before, plus `today-countdown`
  twice), `.verify-runs/verify-all-2026-11-16T00-49-05Z.txt`. Its
  `check.sh --e2e` ran 1331 Playwright tests, all passed, with no Vite crash.

## Live-copy proof (scratch `.backup`, as of 2026-11-15)

The script refuses a path containing `LifeView/data` or `LifeView-backups`,
one ending in `lifeview.db`, and a missing file (both checked). It migrates
the copy (0045), finds the Goal by data alone (the one live Dated Measured
POUNDS Goal that is not settled), switches it on through `edit_goal`, and
prints the state with every `name` stripped (condensed below from its JSON).

```
dated measured POUNDS goals: [3]
before switch, /countdown: None
goal 3, area 1, target_date 2026-12-07, checkpoint null, days_left 22
weight  from 2150  target 2000  current 2089  expected_today 2036  behind_by 53  POUNDS
habits  [habit 9: day, done 1 of 1, period_end 2026-11-15, days_left 1, slack 1, not paused]
gains_due null   eating []   habit_ids [9]   allowance_ids []
level: at_risk
```

The line runs from the Goal's creation (2026-09-06, 215.0) to 2026-12-07
(200.0); on Nov 15 it reads 203.6 against a 208.9 weigh-in, 5.3 lb behind,
so the level is **at risk** on the weight rule alone. The Goal serves one
daily Habit (already done today, 1 to spare) and no Allowance, and no Program
points at that Habit, so no Gains are listed. 147b's live copy showed the
gym Habit and both food Allowances linked to the other Goal, which is not
dated until the Dec 1 plan.

## Mutation proofs

Each mutant was applied by exact string edit, its targets run, the original
bytes written back and the checksum compared (never through git). Python
targets: the three 147c files plus `test_api_edit.py`. Web mutants
type-check (`tsc -b`) before `countdown.today.spec.ts` runs on chromium.

| Mutant | Side | Red tests |
|---|---|---|
| M1 a breach (yesterday or today) makes the level at risk | spec | `test_eating_never_moves_the_level`, `test_eating_is_not_read_by_the_level[eating2]`, `test_behind_by_boundary[-5-on_pace]`, `[0-on_pace]`, `test_slack_boundary[1-on_pace]` |
| M2 drop the `slack < 0` rule | spec | `test_slack_boundary[-1-missed]`, `test_the_gym_weeks_slack_on_a_saturday[0-missed]`, `test_a_paused_week_neither_misses_nor_risks`, `test_the_route_answers_the_state_its_level_and_its_ids` |
| M3 lifts listed by `today + 7 days`, not the period | spec | `test_gains_due_lists_through_the_gym_weeks_last_day_not_the_day_after`, `test_a_missed_lift_is_listed_first_and_misses_the_countdown`, `test_a_lift_overdue_before_the_month_gets_its_window_due_date` |
| M3b lifts listed by `today + 3 days` | spec | `test_gains_due_lists_through_…`, `test_a_missed_lift_is_listed_first_…` |
| M5 an Open-ended Goal may switch on | spec | `test_an_open_ended_goal_is_refused_in_words`, `test_core_refuses_an_open_ended_goal_and_a_non_bool` |
| M12 drop the missed-strength-Checkpoint rule | spec | `test_a_missed_strength_checkpoint_is_missed`, `test_a_missed_strength_month_stays_missed_after_a_gain` |
| M6 `slack <= 0` is missed | over | `test_slack_boundary[0-at_risk]`, `test_the_gym_weeks_slack_on_a_saturday[1-at_risk]` |
| M7 `behind_by >= 0` is at risk | over | 6: `test_behind_by_boundary[0-on_pace]`, `test_behind_the_goals_own_line[2075-on_pace]`, `test_eating_is_not_read_by_the_level[*]` (3), `test_slack_boundary[1-on_pace]` |
| M8 a lift due the day after the period is listed | over | `test_gains_due_lists_through_…`, `test_a_missed_lift_is_listed_first_…` |
| M9 an Overdue Goal (to 30 days) is chosen | over | `test_a_settled_overdue_or_deleted_goal_is_skipped[overdue]` |
| M10 Achieved/Missed Goals are chosen | over | `…_is_skipped[achieved]`, `…[missed]` |
| M11 a tie goes to the higher id | over | `test_the_soonest_switched_on_goal_wins_and_a_tie_goes_to_the_lower_id` |
| M13 147a's due dates even under a strength Checkpoint | over | `test_a_lift_overdue_before_the_month_gets_its_window_due_date` |
| M14 a short Floor reads `breach` | over | `test_eating_reads_yesterdays_verdict_and_todays_gauge[floor-short]` |
| M15 a paused week's slack counts | over | `test_a_paused_week_neither_misses_nor_risks` |
| M16 a not-yet-started Allowance is absorbed | over | `test_absorbs_exactly_the_live_rows_it_shows` |
| M17 a truthy non-bool is accepted | over | `test_a_non_bool_is_a_400_not_a_422[*]` (5), `test_core_refuses_an_open_ended_goal_and_a_non_bool` |
| M18 the last closed period is "yesterday" whenever it closed | over | `test_a_week_still_running_has_no_verdict_yesterday` |
| W1 absorbed Habits stay in the commitments list | spec | `the absorbed rows leave the commitments list and appear only in the block` |
| W1b absorbed Allowances stay in the commitments list | spec | the same |
| W6 the switch is offered on an Open-ended Goal | spec | `the switch on the Goal block › a Dated Goal offers it …` |
| W7 the block sits below the Alert zone | spec | all 6 `… reads as a word and --token, light/dark` |
| W8 the block's tick posts for another Habit | spec | `Gym ticks from inside the block` |
| W5b days left at 14px | spec | `days left is the largest figure on Today` |
| W2 at risk painted `--good` | over | `at risk reads as a word and --accent, light`, `, dark` |
| W3 missed painted amber | over | `missed reads as a word and --bad, light`, `, dark` |
| W4 every yesterday line painted `--bad` | over | `a met yesterday is not painted --bad` |

W5 (days left at 30px) stayed green, correctly: 30px is still the largest
figure on the page, so the rule held. W5b is the mutant that breaks it. A
first W8 (rendering the week line in place of the row) failed `tsc` on an
unread import, so it was replaced by the form above.

## Orchestrator fix-up (2026-11-15): no spare day is a risk only in a multi-day period

D4's `slack == 0 → at_risk` made a linked **daily** Habit read at risk every
morning until ticked (the implementer flagged it), so 147d's 06:00 Countdown
would have been amber daily. A daily Habit not yet done today is today's
task, not a risk; a week with one session left and one day left is. The rule
now skips `cadence == "day"`. Test first:
`test_no_spare_day_is_a_risk_only_in_a_multi_day_period[day-on_pace]` failed
on the old rule. `today-countdown.mjs` now seeds a 7-per-week Habit anchored
today (zero slack until one tick) and opens the collapsed "This week"
group; PASS on iPhone 13 light and iPhone SE dark.
