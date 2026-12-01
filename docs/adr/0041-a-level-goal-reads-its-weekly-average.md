# LVTM-0041 — A level Goal reads its weekly average, never one Reading

Decided 2026-11-30 by the user ([162](../../updates/backlog/162-a-level-goal-reads-its-weekly-average.md)).
**Amends [LVTM-0011](./0011-measured-goals-fold-a-reading-log.md)**: a `level`
Goal's `current` was "the latest live Reading"; it is now a weekly average.
`sum` Goals are unchanged.

## Decision

Readings stay daily and append-only; nothing about the log changes. What a
`level` Goal *reads* from it changes, everywhere it is read:

```
week        = a Pacific Monday–Sunday calendar week (the period alignment of LVTM-0008)
week_avg(w) = mean of the live Readings dated in w   (exact Fraction; rounded only for display)
current     = week_avg of the latest COMPLETED week that has a Reading;
              else week_avg of this week so far;      (no completed week has one yet)
              else start_value                         (no Readings at all)
verdict(d)  = week_avg of the latest completed week ending on or before d
              that has a Reading                        (a Goal's or a Checkpoint's due date)
```

- Every reader of `current` follows: the headline and %, the bot's
  Reading receipt, the Checkpoint `current_value` and `behind_by`, the
  Countdown's weight line and push, the Countdown's pace state.
- **Pace compares like with like.** `expected` is read at the **Sunday**
  that closes the week `current` came from, not today, or a figure ~4
  days stale would always read "behind".
- **This week so far** is shown beside the headline, small, with its
  count of weigh-ins; it never feeds a verdict, a % or a pace.
- The chart keeps every daily Reading (as faint points) and draws the
  weekly averages as the line.

The user's words: *"we should still keep the daily weight data but
display weekly averages and those should be compared to our weight loss
goals."*

## Why

A single weigh-in swings ±2 lb with water. LVTM-0011 already refused to
let a single crossing auto-close a Goal for that reason, but still let one
reading set the headline, the %, a Checkpoint's verdict and the pace — so
the Countdown could turn amber or green on water. A week's mean is what
the trend actually is.

## Considered options

- **The 7 days ending on the latest weigh-in** (offered as the
  recommendation): moves with every weigh-in and is never short a day.
  Rejected for the calendar week, which the user can name and which
  settles.
- **Last 7 days from today**: shrinks when weigh-ins are skipped.
- **Headline = this week so far**: jumps early in the week on one or two
  readings.
- **Verdict = the due date's own week up to the date**: Dec 7 2026 is a
  Monday, so the first verdict would have been one reading.
- **Verdict = the 7 days ending on the due date**: a figure that appears
  on no week the chart shows.
- **Weight Goals only**: a unit special case; a monthly-measured `level`
  Goal averages its one reading, so the rule costs it nothing.

## Consequences

- ⚠️ A verdict ignores Readings after the last completed week before the
  due date: up to six days for a mid-week date (Mar 31 2027, a Wednesday,
  is judged on Mar 23–29). Accepted for a full week every time.
- ⚠️ The headline lags: it changes on Mondays. That is the point.
- `core.goal_readings.current_value` is still the one place `current` is
  folded; every caller keeps calling it. A second fold of "current" for
  `level` Goals is the bug to watch for.
- Readings still never earn, and nothing auto-closes (LVTM-0011, 0013).
