# 147c — The Countdown on Today, and the switch that picks its Goal

Status: backlog
Parent: [147](147-make-the-gym-commitment-loud.md) (grilling outcome, decisions 10–13)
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
