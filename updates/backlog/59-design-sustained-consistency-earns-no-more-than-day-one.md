# 59 — Design: sustained consistency earns no more than day one

Status: needs-decision — **documented only, deliberately not implemented**
Raised by: the user

> *"for every day that I complete the full today — allowances and habits
> and tasks — I should earn more XP for those same items than the day
> before, since it gets harder and harder to continue... this allows the
> philosophy of improving 1% every day"*

## What the system does today

```
xp_rate: habit_completion 5 · allowance_period_met 5 · task_completed 5 · goal_achieved 100
```

A completion is priced by `core.economy_price.price(entity, as_of_date,
met)` — a flat lookup of the rate in force on that date, multiplied by
the entity's weight. **Day 1 and day 300 of the same Habit pay the same
5 XP.**

The only consistency-aware pricing that exists:

| Mechanism | What it does | Shape |
|---|---|---|
| `is_milestone_streak` | Bonus + a Shield at streak 10 / 25 / 50 / 100, then every 100 | discrete steps |
| `streak_break_loss` | Charges 25% of the XP a streak banked, once, when it breaks | penalty |

So the economy today is built on **loss aversion** — keeping a streak
protects XP you already have — plus four milestone jumps. There is no
continuous escalation, and nothing at all rewards *a complete day* as a
unit.

## The gap is real

The user's model is that each additional day is harder to sustain than
the last, so the same action should be worth more. The current model
prices the action, not the difficulty of having kept going. Under it, a
40-day run is 200 XP — identical to forty scattered days, which is
plainly a different achievement.

## What a design would have to answer

Not implementing this now, because four of the project's own ADRs bear on
it and at least two constrain it hard.

**1. ⚠️ XP is a fold, so a multiplier re-prices history.**
[LVTM-0026](../../docs/adr/0026-the-economy-is-a-fold-not-a-ledger.md) —
there is no ledger; every XP figure is recomputed from the logs on every
read. If a completion's price depends on the streak *at that moment*,
then a **Correction** to an old completion re-prices every day after it
(LVTM-0025). That is not a reason to refuse the feature, but it is the
hardest part of it and must be designed before it is coded. The
multiplier has to be a pure function of the fold's own state at that
point in the walk — never a stored number.

**2. ⚠️ It must not become a lifetime score.**
[LVTM-0012](../../docs/adr/0012-xp-is-windowed-growth-from-a-baseline.md)
forbids a lifetime total and requires every figure to carry its `since`.
An uncapped compounding multiplier makes day 300 worth so much more than
day 30 that a 30-day window silently becomes a lifetime ranking. A cap,
or a multiplier that plateaus, is likely required.

**3. A "perfect day" bonus passes LVTM-0013's test, and that is worth
knowing.**
[LVTM-0013](../../docs/adr/0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md):
*"Before adding any earn source, name what it would be like to forgo it;
if you cannot, it must not earn."* A perfect day has an obvious forgone
twin — the day you missed one thing — so it qualifies. It also has a
trigger that **already exists and is already a fold**:
`core.heatmap.mark_for_day` returns `ALL_SATISFIED` for exactly this
condition ([LVTM-0022](../../docs/adr/0022-the-heatmap-is-the-economy-drawn.md)).
That is the natural hook, and it means the bonus and the heatmap can
never disagree.

**4. Rates are versioned, and this is a new axis.**
`xp_rate` rows are appended with an `effective_from` and looked up
as-of-the-date, never overwritten. A consistency multiplier is not a rate
change — it varies per-entity per-day rather than globally — so it needs
its own place in the model, not a row in that table.

## Two shapes to choose between

- **A streak multiplier per commitment.** Each Habit's own run makes its
  own completions worth more. Rewards depth in one thing.
- **A perfect-day multiplier across the board.** Consecutive
  `ALL_SATISFIED` days raise what *that day's* completions are worth.
  Rewards breadth, matches the user's wording ("complete the full
  today"), and reuses the existing heatmap fold.

⚠️ They are not equivalent and should not be blended without deciding
which behaviour is wanted. The second is closer to what was asked and is
the cheaper of the two, because its trigger already exists.

## Not decided here

Whether to build it, which shape, the growth curve, and the cap. This
ticket exists to record that **the gap is real and the system does not
currently do this**, which was the question asked.
