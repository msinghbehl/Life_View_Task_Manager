# LVTM-0013 — Pre-commitment earns; every earn has a forgone twin

> ⚠️ **Tightened 2026-08-30 by
> [LVTM-0026](./0026-the-economy-is-a-fold-not-a-ledger.md).** With the `ledger`
> table deleted, realized XP is priced by the *same* as-of-the-date lookup
> that always priced the counterfactual. The mirror this ADR describes stops
> being a design principle held by discipline and becomes **one code path with
> a `met` / `not met` branch** — so an earn without a forgone twin is now hard
> to write rather than merely forbidden.

Decided 2026-08-29 in
[09 — Progression system](../../updates/shipped/09-progression-xp-levels.md)
(D5/D6/D7/D10/D14). Answers the ticket's *"anti-gaming"* question
structurally, and settles the two economy questions
[LVTM-0011](./0011-measured-goals-fold-a-reading-log.md) deferred.

**XP is earned only where a standard was declared in advance. You can only
forgo what you could have earned, and you can only earn what you could have
forgone — the earn and forgone views are mirror images, and anything paying
XP without a forgone twin is a hole in the mirror.**

```
EARNS                              FORGONE TWIN
  Habit period met                   period due, not met
  Allowance period closed `met`      period closed breached
  Dated Goal → Achieved              Goal → Missed / overdue
  Dated Task completed               due date passed, not done
  Streak / Allowance milestone       — (a bonus; see below)

EARNS NOTHING
  Dateless Task completed      no schedule ⇒ no twin
  Idea / Note captured         capture is not growth
  A Reading                    no schedule ⇒ no twin
```

## The mirror is what makes the rule derivable

Forgone XP — *"what I could have had if I had stayed consistent"* — is only
definable where **a schedule said something was due**. Habits carry a
weekday-set or N-per-week schedule, Allowances carry periods, dated Goals and
Tasks carry dates. A Task you never captured has no counterfactual, and
inventing one would be fiction.

Running that constraint **backwards** yields the earn rule, which is why this
is one decision rather than two. And the asymmetry it exposes lands exactly on
the ticket's named exploit — *"XP is trivially farmable by capturing trivial
Tasks"* — while explaining the cause rather than blocking the symptom: an
`Item` is free to create and self-graded, so a Task captured and completed in
one breath **declared nothing**.

This is why **no daily cap exists**. A cap punishes the wrong day — the
Saturday you did the gym, held every Allowance and closed four dated Tasks is
the day you most want counted honestly, and capping it makes the per-Area
breakdown understate your best days, which is the one direction the number
must not lie in.

The one residual closes by reading the rule strictly rather than adding a
mechanism: **a dated Task earns only if its `due_date` was set on a day
strictly earlier than the completion day.** A due date set this morning for
this afternoon is not a commitment made in advance.

A dateless Task is still captured, tracked, completed and displayed. It is
excluded from **growth**, not from the product — which gives 01's dateless
**Open Loop** a clean economic reading: an open loop is not growth, it is
**inventory**.

## Pricing is per required completion, never per period

A flat per-period rate ships a **bug**. `CONTEXT.md` defines a **Period** as
*"a scheduled day for a weekday-set Habit, a 7-day anchored week for an
N-per-week Habit"*:

| Habit | Periods/week | Flat 10/period |
|---|---|---|
| Floss, daily | 7 | 70 |
| Gym, Mon/Wed/Fri *(weekday-set)* | 3 | **30** |
| Gym, 3×/week *(N-per-week)* | 1 | **10** |

The last two rows are **the same commitment expressed two ways**, paying 3:1
differently. 01 D5 chose two schedule kinds so that a 3×/week gym habit would
not *"show four misses a week"*; a per-period rate smuggles that same
asymmetry back in through the economy.

```
habit_award(period)     = base × required_completions(period) × weight
allowance_award(period) = base × 1                            × weight
goal_award              = base_goal × weight
task_award              = base × weight            (weight = priority)
```

**Allowances need no equivalent repair** — a daily Cap closes 30 periods a
month and a monthly Cap closes one, but there is only one way to express a
given Allowance, so there is no ambiguity and no bug. The frequency
difference is real, and `weight` tunes it.

## Configuration is versioned, never overwritten

Forgone XP must be priced at **historical** rates — 01 D13 bakes deltas in at
award time so *"you never wake up three levels lower because a rule changed"*
— but the obvious way to get that is nightly rows, and
[LVTM-0006](./0006-nothing-derived-is-stored.md)'s central win is that *"the
nightly job mutates nothing."*

```sql
xp_rates       { id, event, xp, effective_from }
entity_weights { id, entity_type, entity_id, weight, effective_from }

forgone(a,b) = Σ over periods due-and-not-met in [a,b] of
                 rate(event, period_start) × weight(entity, period_start)
```

A rate is **configuration** — an input, not a derivative — so storing it does
not store derived state. It earns its keep honestly: realized XP never needs
it. **The tables exist solely to price the counterfactual**, the one number
that could not have been baked in, because nothing happened to bake it at.

A mutable `weight` column would be precisely LVTM-0011's founding bug — *"the
one column where writing a new fact destroys the old one"*, a hard delete
wearing an `UPDATE`.

Rejected nightly `missed` rows (reverses LVTM-0006; the job stops being a pure
notifier and one night the VPS is down leaves a permanent forgone-blind gap)
and read-time pricing at current rates (retuning silently rewrites what you
could have had in every past month). Rejected freezing weight at creation —
the `Anchor` treatment guarantees reproducibility, but a misjudged weight is
then unfixable without restarting the Habit and losing its streak.

## Measured Goals need no special economy rules

The mirror answers both questions
[LVTM-0011](./0011-measured-goals-fold-a-reading-log.md) left open:

- **A Reading never earns.** It has no schedule — 13 D5 refused to put one on
  the Goal, because *"that field is a Habit's schedule"* — so it has no twin.
  This reaches 13 D5's own conclusion (*"rewarding the reading rewards
  logging, rewarding the movement rewards your metabolism, and only one of
  those is a thing you did"*) by a completely independent route.
- **A measured Goal pays on `Achieved`**, like any Goal. `target_value` is a
  pre-commitment, but the *moment* matters: the twin of "achieved" is
  "missed", and both are **status** events. 13 D7 already made the crossing
  *"a prompt, never an auto-close"*, so the Ledger follows status, not
  physiology — pricing the crossing would fire repeatedly as a ±2 lb water
  swing oscillates across the target.

Wanting the weighing discipline rewarded needs nothing new: a Habit *"weigh in
every Sunday"* linked to the Goal is pre-committed, has a schedule, has a
twin, and earns like any Habit.

## For the next engineer

- **Before adding any earn source, name its forgone twin.** If you cannot,
  the source is unearnable — that is the whole test, and it is cheaper than
  re-deriving the anti-gaming argument each time.
- **Never overwrite a row in `xp_rates` or `entity_weights`.** Append with a
  new `effective_from`. An `UPDATE` here silently rewrites history that is
  displayed next to un-rewritten history.
- **Both lookups are as-of-a-date, never as-of-now.** A forgone figure
  computed with today's rate against last March's misses is wrong in a way
  that looks completely plausible.
- **Milestones are the one earn with no twin, deliberately.** They are a
  *bonus* on a streak that already earned, priced as a share of what that
  streak banked — so they scale with weight automatically and add no tuning
  number. Do not let that exception become a precedent for others.
- A dateless Task earning nothing is **not** a bug report. It is this ADR.
