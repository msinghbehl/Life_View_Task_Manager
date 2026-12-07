# 65 — Weight tracking: the weigh-in captures a number, and the series charts

Status: shipped 2026-09-10
Asked for by: the user — *"for every weigh in, it also asks for the weight in lbs and charts it, with daily, weekly and monthly views"*

## What already existed, and what actually didn't

Most of this was built. `goal_reading` (LVTM-0011's Reading log),
`GET /widgets/measure-chart` returning the full series, a `useMeasureChart`
hook, and a bot that already parses *"weight 213 lbs"* into a
`ReadingOperation`.

The gap was narrower and worse than "no chart":

```
goal_reading: 0 rows
```

**Four days of weigh-ins had produced no measurement at all.** The Habit
was a tick; nothing ever asked for the number, and nothing about the
screen said one was missing.

⚠️ Worse, the Area page rendered `current_value` — which for a Goal with
no Readings is its **start value**. So it displayed `215.0 lb`, a figure
indistinguishable from a real measurement that happened to equal it.
That is the failure this project keeps finding: a missing value shown as
a confident number.

## D1 — the ask is driven by a link, never by a name

`core.goal_readings.measured_goals_awaiting_reading(conn, habit_id, day)`
returns the measured Goals a Habit **serves** (`goal_link`, LVTM-0019 —
*a Goal absorbs what serves it*) that have no Reading on that day.

Nothing matches on the word "weigh". Link a different Habit to a measured
Goal and it prompts instead, with no code change — a test pins exactly
that by asking an *unlinked* Habit still called "Log weight" and asserting
silence.

⚠️ It returns nothing once the day has a Reading, so saying the number in
the same breath (*"weighed in, 213 lbs"*) is never followed by a
redundant question. Per-day, so yesterday's reading does not silence
today.

## D2 — the ask rides the receipt; it is not a new push

[LVTM-0015](../../docs/adr/0015-a-push-is-a-question.md) allows exactly
three push kinds and says a fact **caused by a write** rides that write's
receipt for free. Completing the Habit is the write; the question travels
on its receipt:

```
✅ Log weight done — streak 5

📏 What did it read? Reply with the number for Reach target weight (pounds).
```

No fourth push kind, no scheduler, no state to remember.

## D3 — the chart is inline SVG, and the grain aggregates

`MeasureChart` draws a polyline, dots, and a dashed rule at the target.
No charting library: the project's rule is *keep dependencies minimal*,
and this is a line and some circles.

⚠️ **The grain aggregates, it does not filter.** Weekly does not mean
"the last week" — it means one point per week, averaged from that week's
Readings. A sparse series still draws a readable trend, every Reading is
represented at every grain, and switching grain never hides data.

Two details worth keeping:

- **The scale spans the readings *and* both bounds**, so the target line
  is always on-canvas. Fitted to the readings alone it would slide off
  the top exactly as you approached the target.
- **The delta is coloured by direction, not sign.** `-1.4 lb` is green
  for a descending Goal; the same number would be neutral on an ascending
  one. Losing weight and growing savings are both progress.

## Verified

```
D: 5 points   axis 09-07 → 09-11
W: 1 point    axis w/c 09-07
M: 1 point    axis 2026-09
```

Rehearsed on a `VACUUM INTO` copy with seeded Readings. **Only the link
was applied to live data — no Readings were fabricated**; the series
starts with the user's next real weigh-in.
