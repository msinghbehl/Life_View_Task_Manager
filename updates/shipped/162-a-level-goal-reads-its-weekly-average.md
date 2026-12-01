# 162 — A level Goal reads its weekly average

Status: accepted 2026-11-30 (e47665b; verify-all PASS 48 at e47665b, .verify-runs/verify-all-2026-12-01T04-48-55Z.txt)

Decided by the user 2026-11-30; the rule is
[LVTM-0041](../../docs/adr/0041-a-level-goal-reads-its-weekly-average.md).
Read it first: this ticket implements it and nothing else.

## Why

A `level` Goal (weight) reads its single latest Reading everywhere: the
headline, the %, the bot's receipt, a weight Checkpoint's met/missed, the
Countdown's pace and push. One weigh-in moves ±2 lb with water. The user
wants daily weigh-ins kept and weekly averages displayed and compared to
the Goal.

## Decisions (the user's, 2026-11-30)

1. **Week = Pacific Monday–Sunday calendar week.**
2. **Every `level` Goal**, no unit special case. `sum` Goals unchanged.
3. **Headline = the last completed week's average**, with "this week so
   far X (n weigh-ins)" beneath it, small. Fallbacks per LVTM-0041.
4. **Verdict on a due date = the last completed week ending on or before
   it** (that has a Reading). Dec 7 2026 (Mon) → Nov 30–Dec 6; Mar 31 2027
   (Wed) → Mar 23–29.

## Spec

**D1. The fold** (`core/goal_readings.py`, split a new module if it
passes 300 lines):

- `week_average(conn, goal_id, week_start) -> Fraction | None` — mean of
  live Readings dated in that Monday–Sunday week; `None` if none.
  Exact `Fraction`; amounts stay scaled integers (LVTM-0007).
- `weekly_reading(conn, goal_id, *, on: date) -> WeeklyReading` — a frozen
  dataclass: `value: int` (rounded half-up from the Fraction, in the
  Goal's scaled unit), `week_start: date | None`, `count: int`,
  `source: 'completed_week' | 'week_so_far' | 'start'`. Reads only
  Readings dated `<= on`. Completed = the week's Sunday `< on`.
- `verdict_reading(conn, goal_id, due_on) -> WeeklyReading | None` — the
  latest completed week whose Sunday `<= due_on` with a Reading; `None`
  if no such week.
- `current_value(conn, goal_id)` keeps its signature for `sum`; for
  `level` it now needs `today` — add a required keyword `today` and
  update **every** caller (grep: `goal_progress`, `goal_checkpoint_folds`,
  `countdown`, `bot_ops/execute_writes`, `api_routes/widgets/goals`).
  ⚠️ No caller may keep reading "the latest Reading" for a `level` Goal:
  `_latest_live_reading` and `goal_checkpoint_folds._closing_reading`
  have no `level` callers left when you are done (a test asserts this).
- `progress` follows `current_value`.

**D2. Checkpoints** (`core/goal_checkpoint_folds.py`): a weight
Checkpoint's `closing_value` and met/missed use `verdict_reading(due_on)`.
`behind_by` compares `current` against `straight_line(...)` read at the
**Sunday of `current`'s week**, not today (LVTM-0041 "pace compares like
with like"). When `current` is `week_so_far` or `start`, read the line at
today as now.

**D3. Countdown** (`core/countdown.py`, `notifier_ops/countdown_push.py`):
same `current`, same Sunday-anchored `expected`; the push says
`Weight 207.4 (week avg) → 205.0`. The at-risk/missed rules are unchanged
apart from reading this figure.

**D4. The bot's Reading receipt** (`bot_ops/execute_writes.py`): for a
`level` Goal,
`📈 <Goal>: 209.2 lb logged · week so far 208.6 (3) · last week 209.9 (31% to target)`.
The % is the headline's (last completed week). `sum` receipts unchanged.

**D5. API** — `/widgets/measure-chart` and `/widgets/goal-progress` add,
for `level` Goals: `current_week_start`, `current_source`,
`week_so_far: {value, count} | null`, and `weekly: [{week_start, value,
count}]` (every week with a Reading, oldest first). `/goals/{id}/checkpoints`
adds `closing_week_start`. Existing fields keep their names.

**D6. Web** (`GoalMeasure.tsx`, `measureSeries.ts`, checkpoint and
countdown components):
- Headline = `current_value` with a quiet label "week of Nov 30 avg";
  beneath it "this week so far 208.6 · 3 weigh-ins" when present.
- Chart: daily Readings as faint dots, the weekly averages as the line,
  for `level` Goals at every grain; `W` is the default grain for `level`.
  The headline still never comes from the chart (existing rule).
- Checkpoint rows name the week a verdict used ("week of Dec 21").
- Figures in JetBrains Mono, tabular (LVTM-0036).

**D7. Docs** — CONTEXT.md gains **Weekly average** (glossary, no
implementation), and **Reading**'s entry points at it; CLAUDE.md's
LVTM-0011 bullet says a `level` Goal folds its weekly average (LVTM-0041).
ADR 0011 gets an "Amended by LVTM-0041" banner.

## Tests

- `tests/test_162_weekly_average.py`, on a fixture whose daily Readings
  differ from their weekly mean (so a latest-Reading regression moves the
  number): week boundaries in Pacific (a Sunday 23:00 reading is last
  week's); completed vs so-far vs start fallbacks; an empty last week falls
  back to the latest earlier week with Readings; voiding a Reading moves
  the average; verdict for a Monday, a Wednesday and a Sunday due date;
  `sum` Goals unchanged; rounding half-up on a .5; the receipt text; the
  Checkpoint `behind_by` anchored at that Sunday.
- A guard test: no `level` path calls `_latest_live_reading` /
  `_closing_reading` (AST or a monkeypatched spy that fails if called).
- Mutants, each shown to bite: verdict uses the due date's own week; pace
  read at today; average over all Readings ever; latest Reading restored
  for `level`; the week anchored Sunday instead of Monday.
- Update `formal-verify-progression` / `tests/formal/` only if a property
  reads a weight Goal's `current`; say which in the Outcome.
- Playwright (MSW): headline label and week-so-far line; chart line vs
  dots; a Checkpoint row naming its week.
- A verify-lifeview journey on an isolated instance: a weight Goal with
  two weeks of daily Readings shows last week's mean, the week-so-far line,
  and the bot-free API receipt path via `POST` of a Reading. Both themes.
- Gate: a green full `scripts/verify-all`.

## Out of scope

- Closing a Goal from the Check-in (163, which reads `verdict_reading`).
- Any change to what a Reading is, how it is logged, or the block-review
  gate's weigh-in counts (it counts daily Readings, unchanged).

## Outcome (2026-11-30, implementing agent; the orchestrator re-verifies)

Built to the spec. The fold is `core/goal_weekly.py` (`week_average`,
`weekly_reading`, `week_so_far`, `verdict_reading`, `weekly_series`);
`current_value(conn, id, *, today)` and `progress(..., *, today)` now require
`today` and `level` reads it from there. `_latest_live_reading` and
`_closing_reading` are deleted (guard test
`test_nothing_reads_the_latest_reading_of_a_level_goal_any_more`).

**Mutants, each reintroduced, watched failing on an assertion, restored**
- Verdict uses the due date's own week: `test_the_verdict_is_the_last_completed_week_ending_on_or_before_the_due_date[monday]`.
- Checkpoint pace read at today: `test_behind_by_reads_the_line_at_the_sunday_of_the_weeks_average`.
- Countdown pace read at today: `tests/test_147c_countdown.py::test_the_goal_line_reads_the_last_weeks_mean_at_that_weeks_sunday`.
- Average over all Readings ever: `test_the_headline_is_the_last_completed_week_not_the_latest_reading` (and 8 more).
- Latest Reading restored for `level`: `test_the_headline_is_the_last_completed_week_not_the_latest_reading`.
- Week anchored Sunday: `test_week_average_is_the_exact_mean_of_that_monday_week` (and 10 more).
- Re-adding `_latest_live_reading`: the guard test.

**Deviations**
- `core/periods.py` had only a Sunday-start week helper, so `monday_week_period` was added beside it.
- `verdict_reading` takes an optional `today=`; the checkpoint fold passes it so a week still in progress is never a verdict for a future due date.
- The receipt keeps the existing unit word (`POUNDS`), not `lb`: `... 209.2 POUNDS logged · week so far 208.9 (2) · last week 205.3 (78% to target)`. Before any completed week it ends `(N% to target)` with no "last week". The text lives in the new `bot_ops/reading_receipt.py` (`execute_writes.py` was at 290 lines).
- Extra API fields beyond D5: `current_week_start`/`current_source` on the weight Checkpoint and the Countdown weight line (the UI labels need them). The Countdown push says `(week avg)` or `(week so far)`.
- Level Goals' chart grain pills are `W`/`M` (default `W`); the daily dots are always drawn, so `D` would duplicate `W`. `M` is the mean of the weekly averages in a month.
- `GET /widgets/goal-progress` also carries the weekly fields; both widgets now take `today`.
- No HTTP route logs a Reading (only the bot does), so the journey seeds Readings through `scripts/goals.py` and the receipt is proven in pytest only.
- `web/src/lib/types.ts` moved `MeasureChartItem` to `measureTypes.ts` to stay under its ceiling (pin lowered 331 to 319); `scripts/goals.py` threads `today` instead of reading the clock (pin 301 unchanged).
- Existing tests rewritten to the new semantics: `test_147b_checkpoints.py` (8), `test_147c_countdown.py`, `test_147c_level.py` (2), `test_147d_countdown_push.py`, `test_goal_readings.py` level class, `test_api_areas_summary.py` (53 to 43), plus `today=` added to callers in five more files. Journeys `area-page-redesign`, `goal-plan` updated for the same reason.

**Formal checks.** `grep` of `tests/formal/` for `current_value`, `goal_readings`, `measure_kind` found nothing: the progression and shown-peak properties never read a weight Goal's current, so no property changed.

**Baselines re-recorded (chromium, 10 files; each moved because the level-Goal headline label, weekly-line chart or week-of text is now on screen)**
`fitness-area-{light,dark}-{390,1280}`, `planned-goal-{light,dark}-{320,390}`, `countdown-{light,dark}-390`.

## Acceptance (orchestrator)

- Own mutants on `core/goal_weekly.py`: a Sunday counted as a completed
  week, banker's rounding, a Sunday due date excluded from its own verdict
  each fail on an assertion. Counting Readings dated after `on` survives,
  and is equivalent: `add_reading` refuses a future date, and
  `weekly_reading` is only called with today.
- Screenshot read: the weekly headline, week-so-far line and W/M chart
  (iPhone 13 light).
- verify-all PASS 48 at e47665b, including the new weekly-average journey
  in both device/scheme pairs and the 10 re-recorded baselines.
