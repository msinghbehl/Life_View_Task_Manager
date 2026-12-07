# LVTM-0008 — Period alignment is a property of what's tracked

Decided 2026-08-18 in
[03 — Backend & data architecture](../../updates/shipped/03-backend-data-architecture.md)
(D5). **Fills a gap left open by
[01 — Domain model](../../updates/shipped/01-domain-model-task-goal-habit.md)
D5**; leaves ticket 10 D3 unchanged.

There is no single global "when does a week start". Alignment is decided
per tracked thing, by one test:

> **Does this period have to reconcile against something outside the app?**

| | Period | Alignment |
|---|---|---|
| Habit, weekday-set (Mon/Wed/Fri) | the scheduled **day** | n/a — a day is a day |
| Habit, **N-per-week** | 7 days | **anchored to the habit's start day** |
| Allowance `day` | calendar day | midnight Pacific |
| Allowance `week` | calendar week | **Sunday-start** |
| Allowance `month` | calendar month | resets on the 1st |

**Timezone is `America/Los_Angeles`**, fixed and recorded, per
[LVTM-0001](./0001-derive-dont-store-counters.md)'s requirement that
"midnight must not drift". DST shifts Pacific twice a year while UTC does
not — which is precisely why it is written down rather than assumed.

## The gap this fills

Ticket 01 D5 says an N-per-week Habit *"streaks in consecutive weeks
hitting quota"* — but never says **which** weeks. `CONTEXT.md`'s
"calendar-aligned" parenthetical attaches only to the **Allowance** clause.
The Habit week's alignment was genuinely unspecified, not decided-then-
contradicted.

## Why the two cases differ

**A gym week reconciles against nothing.** It is entirely internal, so
anchoring it to the day you started is strictly better. The alternative is
worse than it first looks: with a fixed week, starting a 3×/week habit on a
Wednesday produces a 4-day first period that still demands three sessions.
You are either punished for starting midweek, or forced to wait for the
boundary before anything counts. Anchoring removes both — every period is a
full seven days, and counting starts the moment you start.

**A dollar month reconciles against a great deal**: your paycheck, your
rent, your credit-card statement, "what did I spend in July". A `$200/month`
cap running the 17th to the 16th cannot be checked against any of them, so
it would be untrustworthy at exactly the moment you tried to verify it.

Sunday-start applies only where a *fixed* week is needed — Allowance weeks
and the calendar heatmap. Both are the reconcile-against-an-external-
calendar case, so matching the phone's own calendar is the consistent
choice.

## For the next engineer

- **The anchor never drifts.** It is set once at Habit creation. A **Pause**
  marks periods `paused` but does **not** move the anchor. If the anchor
  moved, the period grid would shift underneath the streak and the fold
  would stop being reproducible — which
  [LVTM-0006](./0006-nothing-derived-is-stored.md) depends on absolutely,
  since nothing is stored to reconcile against.
- **Period boundaries are the subtle part of the whole system.** Every fold
  is only as correct as the buckets it folds into. Test boundaries
  explicitly: DST transitions in both directions, a habit anchored to a
  Sunday, a month period in February, a backdated Entry landing in a closed
  period.
- **Ticket 10 D3 is untouched.** Allowances are calendar-aligned, exactly
  as it said. This ADR only fills in the Habit half.
- The **heatmap renders Sunday-first**
  ([12](../../updates/shipped/12-dashboard-and-heatmap.md)) even though
  N-per-week Habits do not bucket that way — the heatmap grid is a grid of
  *days*, and days are unambiguous. Do not try to shade whole weeks by
  outcome without deciding whose week you mean.
