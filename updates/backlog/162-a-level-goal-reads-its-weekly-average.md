# 162 — A level Goal reads its weekly average

Status: ready-for-agent (specced 2026-11-30)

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
