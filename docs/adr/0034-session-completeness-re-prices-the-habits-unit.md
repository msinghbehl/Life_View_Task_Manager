# LVTM-0034 — Session completeness re-prices the Habit's unit

Decided 2026-09-27 in
[109 — A graded gym session](../../updates/backlog/109-a-graded-gym-session.md).
Applies [LVTM-0030](./0030-consistency-re-prices-the-unit.md)'s pattern a second
time, to a second input, and is the only part of this feature that touches the
economy.

**Finishing 12 of a prescribed 18 sets multiplies the Gym Habit's completion by
12/18 and Forgoes the rest. It mints no new XP: a fully finished Session pays
exactly what the Habit's rate and Weight already say it pays. Showing up stops
being the same as training, and the paycheck does not grow when the card does.**

```
price(entity, as_of_date, met)
    = rate(as_of) x Weight(as_of) x Consistency(streak_before) x Completeness(session)
                                                                 ^^^^^^^^^^^^^^^^^^^^
                            min(1, logged_sets / prescribed_sets), from the FROZEN
                            prescription (LVTM-0032); 1 when the day has no Session

Completeness applies on BOTH branches of `met`, exactly as Consistency does.
```

## Why a bonus was refused, again

The first instinct was partial credit *on top* — the Session earning its own XP
per set. That collides with
[LVTM-0014](./0014-structure-punishes-the-economy-rewards.md): **never scale a
reward by a self-reported magnitude.** You write your own card, so paying per
prescribed set means prescribing 18 instead of 9 doubles the paycheck for the
same gym trip. XP minted by editing a template is the clearest possible version
of the failure that ADR exists to prevent.

Re-pricing inverts the incentive instead of fighting it. `Completeness` is a
multiplier capped at 1 against a rate the Session does not set, so **a bigger
card cannot pay more — it can only be harder to score full marks on.** There is
nothing left to game by inflating the denominator, which is why this needs no
exception to LVTM-0014 and no cap tuned against it.

LVTM-0030 already established that this is the shape to reach for, and why:

> *Multiplying inside that one expression means a Forgone unit is re-priced by
> exactly the factor its realized twin would have been.*

That sentence is the whole of LVTM-0013's mirror, held **by construction**. A
half-finished Session earns half and forgoes half, from one multiplication, with
no second code path to keep in sync.

## The heatmap follows, and that is the point

[LVTM-0022](./0022-the-heatmap-is-the-economy-drawn.md) says the heatmap is the
economy drawn, *"so the two can never disagree."* Grading XP therefore grades
the Mark: `mark(day) = satisfied ÷ required` takes the same fractional
contribution, and a half-finished Session darkens its cell less than a complete
one. This was the alternative to breaking 0022, and it is also just more honest
— a tick that means *I drove there* and a tick that means *I finished the work*
should not print the same square.

⚠️ **The Streak does not grade.** The Gym Habit's period verdict stays
`completions_that_week >= target` — you went, so it counts. This is not an
oversight and it is not new: `core/economy_habit_units.py` already documents that
*"pricing and streaking are allowed to read the same log two different ways,
because LVTM-0022 only demands the Mark and the XP fold agree, never that
'per-unit earned' and 'streak verdict' do."* A bad session must not cost a streak
you honestly earned by attending — that would be
[LVTM-0025](./0025-a-correction-differs-a-backfill-completes.md)'s
honest-logging tax arriving on a fifth gauge.

## Weight is the knob for "a real session should be worth more"

Grading alone means a finished Session pays today's 5 XP, not more. Making it
louder is a **Weight** change — `entity_weight` is empty today, so every entity
sits at 1, and `('habit', 7, 2, <effective_from>)` is one row for 10 XP a
session. It is versioned config under LVTM-0024, so it re-prices forward from
`effective_from` and leaves the existing gym history at its old price, and the
CHECK constraint bounds it to 1/2/3 so it cannot run away. Deliberately a
separate decision from the grading, on a knob that already exists.

## An unopened Session scores zero, and no threshold is needed

The obvious loophole: if an unlogged gym day scored `Completeness = 1`, the
highest-XP move would be **never opening `/train`** — half a logged session
pays 0.5, an unlogged one pays 1.0, and the feature would pay you to abandon it.

The rule that closes it needs no constant. `Completeness` is
`min(1, logged ÷ prescribed)`, and an unopened Session has **zero logged sets**,
so a ticked gym day with nothing logged is worth **nothing** while a Program is
active. No floor for attendance, no tuned partial credit, no special case —
the same one expression, evaluated honestly.

⚠️ **This is an incentive to log, not a tax on honest logging.** Compare 09 D8's
refused overshoot penalty and LVTM-0025's *"never let a backfill lower
anything"*: those refuse costs that land **because** you told the truth. Here the
XP is simply not yet earned, and because the economy is a fold
([LVTM-0026](./0026-the-economy-is-a-fold-not-a-ledger.md)) rather than a
ledger, **backfilling the Session restores it in full** — the streak, the Mark
and the XP move together, weeks later, with no revocation anywhere. A Forgone
figure sitting on an unlogged gym day names its cause as *"Session not logged"*,
per ticket 76.

## Where Completeness is 1, and why that is not a carve-out

`Completeness` is 1 for everything with **no prescription to measure against**:
every non-gym Habit, every Allowance, and every gym day before a Program
existed. That is not a special case bolted on — it is the absence of a
denominator, so there is nothing to grade. The practical consequence is that
this feature ships **without re-pricing a single existing row**, and the
migration adds no economy columns at all.
