# 10 — Limits & allowances ("how much is left today")

Status: ready-for-human
Type: wayfinder:grilling

Blocked by: [01-domain-model-task-goal-habit](../shipped/01-domain-model-task-goal-habit.md) ✅

## Question

How are **Limits** modelled — a per-period ceiling on a quantity, with a
live "how much is left" gauge?

Motivating cases, all named by the user:

- **Fitness** — a daily calorie limit.
- **Financial** — a discretionary / frivolous-spend limit.
- **Leisure** — a daily Netflix or short-form-video time limit.

The stated purpose is *felt restriction*: a gauge that keeps you aware of
how much you're still allowed, so staying in line becomes conscious rather
than accidental. The gauge is the point — an end-of-day verdict is not
enough.

### Why this isn't a Habit

A **Habit** is a floor: do *at least* N, accumulate upward toward a quota,
succeed by reaching it, verdict at period close.
A **Limit** is a ceiling: stay *under* X, accumulate upward toward a bound,
succeed by not reaching it, and the number matters *continuously* through
the period.

Two concrete breaks from the Habit shape decided in
[01 — Domain model](../shipped/01-domain-model-task-goal-habit.md):

- Habit completions are **binary per date**. Limit consumption is
  **quantity-valued** and needs a unit (kcal, £, minutes) and many entries
  per period.
- A Habit's period closes and yields a verdict. A Limit must answer
  "what's left *right now*" at any moment during the period.

What *does* carry over: **period**, **streak**, and **shields**. "Eleven
consecutive days under budget" is mechanically identical to a habit streak,
and a shield absorbing one blown day works the same way.

### The load-bearing fork

- **(a) Limit is a fifth entity**, reusing the period/streak/shield
  machinery but with its own quantity-valued log. Keeps each entity's
  meaning sharp; costs a fifth shape to model and render.
- **(b) Habit and Limit unify** into one entity carrying
  `direction: at_least | at_most` and `measure: binary | quantity`. Elegant,
  and streaks/shields are written once — but it partially reopens D1/D5/D6
  of ticket 01, and a single UI must then serve two opposite motivations
  ("go do it" vs "don't").

If (b) wins, it **amends** ticket 01 rather than invalidating it — record
the amendment on the shipped ticket and in `CONTEXT.md`.

### What else must be settled

- **Naming.** The user's own word is "limit"; alternatives are Allowance,
  Budget (finance-coded, awkward for calories), Cap. Whichever wins, the
  derived gauge is **Remaining**. Pin this before it spreads.
- **Period, and whether it nests.** Calories are naturally daily; a
  frivolous-spend limit is naturally monthly *with a derived daily
  allowance*. Does a Limit have one period, or a period plus a derived
  per-day slice?
- **Rollover.** Does unspent allowance carry forward? Finance says yes;
  "banking" calories is a real technique so fitness may too; screen time
  probably not. Per-Limit setting, or one global rule?
- **How consumption gets logged.** Telegram ("spent £12 on lunch",
  "watched 40 min of reels"), web UI, or both? Manual only for v1, or is
  anything derived automatically? Note the categorization overlap: a
  captured expense may be both a consumption entry and an Item.
- **What a breach costs.** A hard stop is meaningless — nothing stops you
  eating. So the breach is soft and recorded. Does it break the streak?
  Spend a shield? Cost XP? (Coordinate with
  [09 — Progression system](./09-progression-xp-levels.md), which owns the
  magnitudes; this ticket owns whether the event exists.)
- **Is the gauge pace-aware?** "£30 left" vs "£30 left, and it's only the
  8th" are very different signals. Does Remaining account for elapsed time
  in the period, or is it a plain subtraction?
- **Link to Goals.** "Under £200/month on takeaways" plainly serves "Save
  £10k by Dec". Limits should link to Goals many-to-many, consistent with
  D4 — confirm, and decide whether limit adherence feeds Goal progress
  (D3's ladder currently says only linked *Tasks* do).
- **Does the at-least direction exist?** e.g. a 2,000 kcal *minimum*, or a
  7-hour sleep minimum. If yes, that pushes hard toward option (b).

## Blocks

Both of the following need to know Limits exist before they can be
resolved, so they are blocked on this:

- [03 — Backend & data architecture](./03-backend-data-architecture.md) —
  the schema is missing a whole entity and its consumption log without this.
- [05 — Web UI & views spec](./05-web-ui-views-spec.md) — the "how much is
  left today" gauge is a primary daily surface, not a detail.
