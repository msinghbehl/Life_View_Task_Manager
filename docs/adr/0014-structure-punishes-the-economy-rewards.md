# LVTM-0014 — Structure punishes, the economy rewards; you can only lose what you had

Decided 2026-08-29 in
[09 — Progression system](../../updates/shipped/09-progression-xp-levels.md)
(D8/D9). ⚠️ **Amends
[01 D13](../../updates/shipped/01-domain-model-task-goal-habit.md)'s prose** —
XP is *not* lost on overdue or on extension. Discharges the pricing question
[10 D9](../../updates/shipped/10-limits-and-allowances.md) handed forward.

**A realized XP loss prices the destruction of accumulated state, and nothing
else. Only streak-bearing things accumulate, so only they can lose. Overdue
Goals, extensions and lapsed Tasks are punished structurally and cost no XP
at all.**

```
loss = SHARE × Σ xp_delta  WHERE source_id = <entity>
                             AND ts BETWEEN streak_start AND now

Shield spent  → streak held (01 D8) → nothing destroyed → loss 0
Paused        → nothing was due                        → loss 0
Goal / Task   → banks nothing until Achieved           → loss 0
```

## What 01 got right, and the one line it did not

01 D13 split the job in two and was correct about the split:

> **Structure (prevents zombie goals):** every extension requires a new date
> *and* a written reason, and increments a permanent `slip_count`…
> **Economy (motivates):** XP is lost on overdue and on extension.
>
> XP alone cannot do the structural job: you can cheerfully eat a −20 XP hit
> and extend the same goal forever.

The first half stands entirely. The second half **argues against itself**: if
XP cannot do the structural job, and structure is already doing it, then XP
taking a weak swing at the same failure is a second punishment for one event —
and one with no principled magnitude, since nothing was there to take a share
of.

So it doesn't. Overdue Goals and extensions carry **no XP cost**. They are
punished by `slip_count`, the permanent `previous_target_dates[]`, the
`Missed` status and the 3-extension hard cap — all of which are permanent,
visible, and were never in danger of being ignorable.

## Why losses exist at all

The alternative considered first was **no negative XP whatsoever**, on the
grounds that under
[LVTM-0012](./0012-xp-is-windowed-growth-from-a-baseline.md)'s windowing,
*forgone earnings already are the penalty* — a bad month simply shows a
smaller bar.

That was rejected for a reason worth keeping: **forgone earnings cannot
express what a streak break destroys.** Missing one gym day at streak 3 and at
streak 34 forgo the *same* single day, but the second destroys 34 periods of
accumulated standing. Only a loss can say that.

Hence the division, and hence the magnitude:

| | Prices | Fold |
|---|---|---|
| **Loss** | destruction of accumulated state | `Σ Δ<0` in window |
| **Forgone** | absence of activity | due-and-not-met × historical rate |

They are different quantities and neither double-counts the other. A flat
per-event loss was rejected precisely because it erases the streak-3 vs
streak-34 difference — the only thing a loss can say that forgone cannot.

## Overshoot is never priced

10 D9 recorded overshoot magnitude on the period and explicitly deferred
*"whether XP loss scales with overshoot"* to 09. **It does not**, for a reason
stronger than simplicity:

**Scaling the hit by overshoot taxes accurate logging.** The cheapest way to
soften a bad month becomes not logging the last $40 of it — and every fold in
this system is only as good as the log beneath it. That is 13 D5's argument
exactly, which refused to streak body weight because it *"trains you to weigh
in at flattering moments, which corrupts the very log the chart reads from."*
Same failure, different gauge.

It also keeps the economy no more granular than the streak verdict 10 D9
deliberately kept **binary** — $1 over and $100 over both break it. An economy
finer-grained than the rule it prices has the causation backwards.

Overshoot stays **recorded on the period and displayed**. It is simply never
money.

## What falls out free

- **A spent Shield zeroes the loss.** The streak is *held, not advanced*
  (01 D8), so nothing was destroyed — no extra rule needed. 10 D10's
  three-way firewall is untouched and now covers XP too: an overdue Goal
  still cannot burn a gym shield, and a blown calorie day cannot burn either.
- **`Paused` costs nothing, in either fold.** Nothing was due, so there is
  neither a loss nor a forgone figure. The holiday principle holds across the
  whole economy without being restated.
- **Losses never touch the Level.** It folds positive deltas only
  ([LVTM-0012](./0012-xp-is-windowed-growth-from-a-baseline.md)), so
  monotonicity survives the existence of losses with no special case.

## For the next engineer

- **Before pricing any new failure, ask what it destroyed.** If the answer is
  "nothing was banked", the loss is **zero** and the failure belongs in the
  Forgone fold plus its structural record. That is not an oversight to fix.
- **Never add an XP penalty to overdue Goals, extensions or lapsed Tasks.**
  It will look like a gap — 01's prose still reads as though one exists, and
  that prose is superseded by this ADR, not by an omission.
- **Never scale a penalty by a magnitude the user self-reports.** The general
  form of the overshoot argument: any penalty proportional to a logged number
  pays the user to log it smaller.
- **Milestones and breaks share one shape** — a share of what the streak
  banked (20% awarded, 25% charged) — so both scale with `weight`
  automatically and neither needs a tuning number of its own. Taking a streak
  to 100 and breaking it still nets positive; the break still stings.
- If a future change makes Goals accumulate XP *before* completion, this ADR's
  central rule is back in play and a Goal loss becomes computable. Nothing
  currently does.
