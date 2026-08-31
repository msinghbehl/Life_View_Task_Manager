# 25 — Spec: Goals, Readings & the progress ladder

Status: ready-for-agent
Type: spec
Phase: 4 of 10

Blocked by: [24 — Commitments & the period fold](./24-spec-commitments-and-the-period-fold.md)

Vocabulary: [CONTEXT.md](../../CONTEXT.md) → *Commitments*.
Governing ADRs: [LVTM-0011](../../docs/adr/0011-measured-goals-fold-a-reading-log.md),
[LVTM-0014](../../docs/adr/0014-structure-punishes-the-economy-rewards.md),
[LVTM-0019](../../docs/adr/0019-a-goal-absorbs-what-serves-it.md),
[LVTM-0024](../../docs/adr/0024-anything-the-closed-period-fold-reads-is-versioned.md).

## Problem Statement

A **Goal** is an outcome you steer toward, and three things about it resisted
modelling until late:

- **Some measures add up and some replace each other.** Dollars saved and
  pages read are *sums*. Body weight, salary and a rep max are *levels*, where
  each reading supersedes the last and summing weigh-ins is nonsense. Nobody
  noticed, because no example needed a level until a weight tracker.
- ⚠️ **The original progress formula was simply wrong for a level.**
  `current_value / target_value` reports a 197.5 lb weigh-in against a 180 lb
  target as **110% complete** while you are still 17.5 lbs away. This was a
  live bug in a shipped decision, found on the way into ticket 13.
- **A Goal's `current_value` was a stored derived number** — the last column
  in the schema violating LVTM-0006, and the only one where writing a new fact
  *destroyed* the old one: a hard delete wearing an `UPDATE`, in a repo whose
  rule is that nothing is hard-deleted.

Separately, a Goal without a date still needs something to force a reckoning,
and a Goal *with* one must not simply be extendable forever.

## Solution

Build **Goal** as a first-class entity in two **kinds** — Dated and
Open-ended — with an append-only **Reading** log replacing `current_value`,
one progress formula that works ascending and descending, a fixed progress
ladder, and the structural punishments (**slip count**, the three-extension
cap) that mean the economy never has to price a failed Goal at all.

## User Stories

1. As the single user, I want a **Goal** to be its own entity, so that it is
   not a Task wearing extra fields.
2. As the single user, I want a **Dated Goal** with a countdown, so that a
   target date creates real pressure.
3. As the single user, I want an **Open-ended Goal** when a date genuinely
   cannot be decided, so that I am not forced to invent a fake deadline.
4. As the single user, I want an Open-ended Goal to carry a **review cadence**,
   so that something still forces a reckoning at a known moment.
5. As the single user, I want a **Review** every 30 days by default, so that I
   log progress, set a date, or abandon.
6. As the single user, I want two missed reviews to flag the Goal **Stalled**,
   so that quiet abandonment becomes visible.
7. As the single user, I want an Open-ended Goal to convert to Dated the
   moment a date becomes decidable, so that the kinds are a state rather than a
   commitment.
8. As the single user, I want an **Overdue** Goal to stay Active with a
   negative countdown, so that nothing auto-closes behind my back.
9. As the single user, I want to answer an Overdue Goal with Achieved, Extend
   or Missed, so that it waits for a decision rather than making one.
10. As the single user, I want **Extend** to cost a written reason, so that
    moving a date is a deliberate act.
11. As the single user, I want a permanent **slip count** shown forever, so
    that the history of extensions is not erasable.
12. As the single user, I want the previous target dates recorded, so that I
    can see how far a Goal has drifted.
13. As the single user, I want extensions capped at three, so that after the
    third only Achieved or Missed remain.
14. As the single user, I want a **Measured Goal** with a start, a target and a
    unit, so that progress is a real number rather than a feeling.
15. As the single user, I want to declare whether readings **sum** or
    **level**, so that pages-read and body-weight are both modelled correctly.
16. As the single user, I want each weigh-in to supersede the last, so that my
    weight goal never adds 200 and 197.5 together.
17. As the single user, I want dollars-saved to add up, so that a savings goal
    accumulates.
18. As the single user, I want a weight goal from 200 to 180 to read **12.5%**
    at 197.5, so that the number matches reality rather than reporting 110%.
19. As the single user, I want a **chart** of my readings, so that I see the
    trajectory rather than one number.
20. As the single user, I want a mis-typed reading voided rather than erased,
    so that the correction stays visible.
21. As the single user, I want a Goal without a measure to fall back to its
    linked Tasks, so that a qualitative goal still shows progress.
22. As the single user, I want a Goal with neither to be simply Active or
    Achieved, so that there is always *some* honest answer.
23. As the single user, I want to link Tasks, Habits and Allowances to a Goal,
    so that I can see what serves it.
24. As the single user, I want Habit and Allowance adherence **not** to move
    the percentage, so that going to the gym does not fake progress toward
    losing 20 lbs.
25. As the single user, I want a Task serving two Goals to count toward both,
    so that effort is not artificially partitioned.
26. As the single user, I want a required rate — "about 2.5 lbs a week" — so
    that I know what staying on track demands.
27. As the single user, I want that rate to **steepen when I fall behind**, so
    that it stays honest rather than being true only on day one.
28. As the single user, I want hitting my target to be a *prompt* rather than
    an automatic state change, so that I confirm the win rather than being told
    about it.
29. As the single user, I want an overdue Goal to cost me no XP, so that the
    slip count and the extension cap are the punishment rather than being
    charged twice.

## Implementation Decisions

### Kinds

- **Dated Goal** — required target date, drives a countdown.
- **Open-ended Goal** — carries a **review cadence** (default 30 days) in
  place of a deadline. *A deadline's real job is forcing a reckoning at a known
  moment, and a repeating review does the same job repeatedly.* Converts to
  Dated the moment a date becomes decidable.
- **Review** — log progress, set a date, or abandon. **Two missed reviews flag
  the Goal `Stalled`.**
- **Overdue** — where a Dated Goal sits once its target date passes
  un-achieved. Stays **Active**, countdown runs negative, ⚠️ **nothing
  auto-closes**. Pins to Today's **Alert zone** (phase 7), ordered
  slips-exhausted-first.
- **Extend** — costs a written reason, increments the permanent **slip
  count**, records the previous date. ⚠️ **Allowed three times**; after the
  third, only Achieved or Missed remain.

### Measured Goals and Readings

- A **Measured Goal** carries `start_value`, `target_value`, a **Unit** and a
  **measure kind**. It stores ⚠️ **no current value at all**.
- **`measure kind` is `sum` or `level`** — two folds onto one number, ⚠️ **not
  two kinds of Goal**:

  ```
  sum     current = start_value + Σ(live readings)     pages read, $ saved
  level   current = latest live reading                weight, salary, rep max
  ```

- ⚠️ **Deliberately not inferable from the Unit.** `USD` is a sum for money
  saved and a level for net worth; `COUNT` a sum for pages and a level for a
  rep max. It is a declared field.
- ⚠️ **Also not the same thing as an Allowance's `direction`.** A bound is
  *compared against*, so `Cap`/`Floor` is real data. A target is *interpolated
  toward*, so ascending vs descending falls out of the arithmetic's sign and
  needs no field.
- **One progress formula, both directions:**

  ```
  progress = (current − start_value) / (target_value − start_value)

  weight:  (197.5 − 200) / (180 − 200)  =  (−2.5)/(−20)  =  12.5%   ✓
  ⚠️ the old formula gave  197.5/180 = 110%  while 17.5 lbs away
  ```

- **Reading** — one append-only row: amount, date, optional note. ⚠️ Carries
  **no unit of its own**; it inherits the Goal's, because it names **exactly
  one** Goal and a second copy could only ever disagree. Voidable, never hard
  -deleted.
- ⚠️ **A Reading is deliberately not an Entry**, despite the identical shape.
  An **Entry** is *period-scoped*, driving Remaining against a bound inside a
  day, week or month. A **Reading** is *goal-lifetime-scoped*, driving a
  percentage toward a target with no periods at all. The same split that kept
  Habit and Allowance apart. An event that is genuinely both — "$500 into
  savings" — is captured as **two operations from one message**, never derived
  one from the other.

### The progress ladder

Resolved top-down, first match wins:

1. Its **numeric measure**, if it has one.
2. Else the **share of its linked Tasks that are Done**.
3. Else simply **Active / Achieved**.

⚠️ **Habit and Allowance adherence do not feed the percentage.** They are
linked to a Goal to show *what serves it*, not to fake progress toward it.

### Links

- **Tasks, Habits and Allowances link to Goals many-to-many**; most link to
  none.
- **A Task serving two Goals counts toward both percentages** — Goal progress
  is not a partition of effort.
- A **Reading** names exactly one Goal; the M2M on Entries exists for
  containment, and Goals have none.
- **A Goal absorbs what serves it** (LVTM-0019): its chart, its linked Habits
  and Allowances and its contributing items render inside its block. ⚠️ That is
  a **per-surface composition rule**, not a global visibility rule — read
  globally it empties Today, since the gym Habit and calorie Cap both link to a
  weight Goal. Phase 7 implements the rendering; this phase supplies the links.

### Pace, and what a Goal never costs

- **Goal Pace** = `(target_value − current) ÷ weeks left` — **per week**, not
  per day, because a Goal runs in weeks-to-months and "0.36 lbs today" is
  noise. **Dated Goals only**: an Open-ended Goal has no time left to divide
  by and needs none, because a Review is already its reckoning.
- Derived rather than stored, which is what makes it honest — "about 2.5 lbs a
  week" was only ever true on day one, whereas a folded Pace **steepens when
  you fall behind**.
- ⚠️ **Reaching the target is a prompt, not a state change**: *"You hit 180 —
  mark it Achieved?"* Phase 7 owns the moment; this phase must not auto-close.
- ⚠️ **A Goal costs no XP, ever** — not when overdue, not when extended, not
  when missed (LVTM-0014). It is punished **structurally**, by the slip count,
  the recorded previous dates and the three-extension cap. *Structure punishes;
  the economy rewards.* A failed Goal registers only as **Forgone** in phase 5,
  because nothing was banked before completion — *you can only lose what you
  had*.

### Versioning

- ⚠️ **A Task's `due_date` is versioned** (LVTM-0024) — it decides whether a
  period was due at all, so it is read by `mark(day)`.
- ⚠️ **A Measured Goal's `target_value` is *not*** — the closed-period fold
  does not read it. Neither is `area` or `name`. Do not over-version.

## Testing Decisions

**What makes a good test here:** it asserts the folded `current` and the
resulting percentage from a Reading log, and asserts what the ladder falls
through to. Arithmetic correctness is the whole point of this phase, so the
tests are mostly numeric and mostly table-driven.

Tested at the **`core/` fold seam**.

- ⚠️ **The regression that motivated the phase** — a `level` Goal from 200 to
  180 with a 197.5 reading returns **12.5%**, not 110%. Pin it explicitly by
  name so it can never silently return.
- **Ascending and descending through one formula** — a savings goal 0→5000 and
  a weight goal 200→180 both resolve through the same code path.
- **sum vs level folds** — the same reading log under each kind produces
  different `current`s; voiding the latest reading on a `level` Goal falls back
  to the previous one; voiding a middle reading on a `sum` Goal changes the
  total and on a `level` Goal changes nothing.
- **The ladder** — a Goal with a measure ignores its Tasks; one without falls
  to Task share; one with neither reports Active/Achieved; ⚠️ a Goal with
  linked Habits and Allowances and no measure does **not** count their
  adherence.
- **Extensions** — the third succeeds, the fourth is refused; slip count is
  permanent and monotonic; previous dates accumulate; a reason is required.
- **Reviews** — cadence fires on schedule; two misses flag `Stalled`;
  conversion to Dated clears the cadence.
- **Overdue** — countdown goes negative; ⚠️ nothing auto-closes; the Goal
  stays Active.
- **Links** — a Task serving two Goals moves both percentages.
- **Pace** — steepens as you fall behind; absent on Open-ended Goals.
- **Reading vs Entry** — assert a Reading is never written to the Entry log
  and never touches a gauge, and that a "$500 into savings" message produces
  **two** operations rather than one derived from the other.

**Prior art:** phase 3's fold-suite layout. The `sum`/`level` table-driven
tests mirror its outcome-sequence tests.

## Validation gate

Phase 5 does not start until all hold:

- [ ] The 197.5/180/200 case returns 12.5%, by name, as a regression test.
- [ ] `sum` and `level` fold correctly, including voids at the head and middle
      of the log.
- [ ] The progress ladder falls through in order and never counts Habit or
      Allowance adherence.
- [ ] The fourth extension is refused; slip count is permanent.
- [ ] Nothing auto-closes on Overdue or on reaching a target.
- [ ] No `current_value` column exists anywhere.

## Out of Scope

- **XP for an achieved Goal** — phase 5. Note ⚠️ only a **dated** Goal earns.
- **The Goal block's rendering** and the "absorbs what serves it" layout —
  phase 7.
- **The `MeasureChart` component** — phase 7. This phase guarantees the
  reading series is queryable.
- **The achievement prompt's tone and design** — phase 7, where it is called
  out as the one screen where tone matters more than density.
- **Capturing a Reading from chat** — phase 8, which emits a `Reading`
  operation carrying amount + unit + target Goal and ⚠️ deliberately never
  decides whether it sums or levels; that is a property of the Goal.

## Further Notes

⚠️ **The naming collision worth knowing about.** `GoalProgress` once named two
different things — the bot's capture operation and the widget that renders a
Goal. Resolved by renaming *the operation* to **`Reading`**, which also
restored the pattern in the bot's operation list (`Item`, `Entry`,
`Completion`, `Reading` — all entity names). **The widget keeps the name
`GoalProgress`.** Phase 6 and phase 8 must not re-collide them.

The deeper lesson this phase encodes: a stored derived value hid a wrong
formula for months, because a `sum` could be read as a running total and no
example needed a `level`. Removing the column is what made the bug findable.
