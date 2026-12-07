# LVTM-0024 — Anything the closed-period fold reads is versioned

Decided 2026-08-30 in
[15 — Versioning the counterfactual](../../updates/shipped/15-versioning-the-counterfactual.md)
(D1–D6).

**A field is versioned if and only if
[LVTM-0022](./0022-the-heatmap-is-the-economy-drawn.md)'s
`mark(day) = satisfied ÷ required` reads it.**

That is the whole test. It is deliberately *not* a list of columns, and it is
deliberately phrased against a formula that already shipped, so it cannot
drift from the thing it protects.

```
IN  — the fold reads it                OUT — the fold never reads it
  Habit  schedule_kind, schedule_value   area          (a filing decision)
  Habit  anchor_weekday   [frozen]       name, notes
  Habit  state: Paused    [was a bug]    Goal target_value / start_value
  Allowance amount, direction, period    Goal review cadence
  Allowance active        [was a bug]
  Task   due_date         [was a bug]
  weight, xp_rates        [09 D7, done]
```

## Why the test is phrased this way

09 D7 stated the principle as *"anything that **prices** the counterfactual is
versioned, never overwritten"* and applied it to `xp_rates` and
`entity_weights`. Its own formula is
`base × required_completions(period) × weight` — **it versioned the multiplier
and left the quantity mutable.**

Widening *prices* to *is read by the closed-period fold* is what catches the
three fields that were still mutable, and they are the severe ones, because
they do not re-price history — they **erase** it:

- **`Habit.state`** — pause a Habit today and every past period retroactively
  becomes not-due. The heatmap greys backwards and March's forgone XP vanishes.
- **`Allowance.active`** — the same, permanently.
- **`Task.due_date`** — move Monday's missed Task to Friday and Monday's
  requirement disappears. Do that to every missed deadline and your record is
  spotless. That is
  [LVTM-0013](./0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md)'s
  trivial-Task farm running in reverse.

Because LVTM-0022 makes the heatmap and the economy **one fold rendered
twice**, a single test covers the verdict *and* the price, and they cannot
drift apart. The test also **excludes** cleanly, with no judgement call:
`area` is a filing decision, so re-filing a Habit re-files its history, which
is what filing means; a Goal has no closed periods, so versioning
`target_value` would protect nothing and block a legitimate edit.

## When a change takes effect

**`effective_from` is the next boundary of the smallest unit the field
divides into.** One rule, both cases:

| Field | Divisible? | Lands at | The running period |
|---|---|---|---|
| Allowance `amount` | yes, it is a quantity | next **day** | judged against the day-weighted **blend** |
| Habit weekday-set | each day *is* a period | next **day** | exact, nothing to blend |
| Habit N-per-week | no, it is a count | next **period** | unchanged; the new N starts next week |

```
tighten a monthly Cap 2400 -> 2100, edited the 14th

  bound = 2400 × (14/30)  +  2100 × (16/30)
        = one number, one verdict, one heatmap mark
```

**The edit day itself always falls on the old value.** Without that, tightening
a Cap to 2100 at 3pm having already logged 2200 fires a **Breach** receipt
(04 D7 fires on crossing) blaming you for a rule that did not exist an hour
earlier — this ADR's own wrongness, one day wide.

⚠️ **A period never holds two configurations and never yields two verdicts.**
10 made the period the unit of verdict; splitting it would make one month
contribute two outcomes to a streak, put two verdicts in a day-grid cell that
LVTM-0022 defines as one mark per day, and — on a daily Cap edited at 3pm —
pro-rate calories by the hour.

## What is refused rather than versioned

**Blendable → versioned. Non-blendable → refused**, which means archive and
create a new commitment.

```
REFUSED   Allowance direction   Cap <-> Floor
          Allowance period      day <-> month
          Habit  schedule_kind  weekday-set <-> N-per-week
```

A period is judged as a Cap or as a Floor, never as 2230-as-both; there is no
blend to compute because there is no continuity to preserve. A streak spanning
a Cap phase and a Floor phase, or day-periods and month-periods, is not a
number. Refusing costs nothing that existed and costs no code — it is *not
editable in v1* plus an archive action already needed.

This does **not** reintroduce what 09 D7 rejected when it refused to freeze
`weight` at creation (*"a misjudged weight is then unfixable without
restarting the Habit and losing its streak"*). The retunes that argument was
protecting — the bound, the weekday set, the weekly count — are all versioned.
Only the three that change *what a period is* are refused.

⚠️ **A useful consequence:** because `schedule_kind` is refused, a Habit can
never acquire or change an **Anchor**, so CONTEXT's *"set once at creation and
never moved"* survives untouched. Were `schedule_kind` versionable, the anchor
would have to move onto the version row and the period grid would slide
underneath a live streak.

## The shape

**One typed side-table per field-group.** 09 D7 already set this precedent by
choosing two typed tables over one generic one.

```sql
allowance_bounds { id, allowance_id, amount,          effective_from }
habit_schedules  { id, habit_id,     schedule_value,  effective_from }
task_due_dates   { id, task_id,      due_date,        effective_from }
pauses           { id, entity_type, entity_id, start_date, end_date?, voided_at? }

-- Allowance keeps: area, unit, direction, period, archived_from, name
-- Habit keeps:     area, anchor_weekday, best_streak, name
```

Rejected a generic `entity_config_versions { entity_type, entity_id, field,
value, effective_from }`: its single `value` column cannot be INTEGER and TEXT
at once, so a scaled-integer amount round-trips through TEXT — precisely where
[LVTM-0007](./0007-amounts-are-scaled-integers.md)'s banned float creeps back
in — and with no ORM (03) every fold would pivot rows into columns by hand.

Rejected making the entity row itself append-only (SCD-2): Completions,
Entries and Ledger rows point at `habit_id`, so every foreign key would break
or need a second identity key, undoing
[LVTM-0002](./0002-stable-ids-and-soft-delete.md).

**The invariant to hand forward:** *if the fold reads it, it is not a column
on the entity.* The entity row keeps identity and cosmetics. That is this
ADR's test restated as a schema rule.

## Pause and archive were never configuration

`Habit.state` and `Allowance.active` are dropped as columns rather than
versioned, because a pause is an **interval** and a deactivation is a **date**:

- **Pause** is an append-only interval row, voidable like an Entry. A second
  holiday can never erase the first — which is exactly what
  `paused_from` / `paused_until` columns would do, reintroducing this ADR's
  bug inside the fix for it. An open-ended row is *paused indefinitely*.
- **`active`** becomes **`archived_from`**, a date. The commitment stops being
  due from that day and stays due before it.

⚠️ **A partially-paused period closes `met` if it was met, else `paused`.** A
Pause means nothing was ever expected (01 D6), so it must never cost you a
period you had already earned — pause a 3×/week Habit on Wednesday having
already gone three times and the week still closes `met`.

## For the next engineer

- **Adding a column to `habit` or `allowance`? Ask whether
  `satisfied ÷ required` reads it.** If it does, it belongs on a version table,
  not on the entity.
- **Every lookup is as-of-the-date, never as-of-now** — the same rule
  LVTM-0013 already states for `xp_rates` and `entity_weights`, now covering
  the quantity as well as the multiplier.
- **Do not add a tuned rounding rule.** Fractional `required_completions`
  cannot arise: indivisible fields land on period boundaries by construction.
- A refused edit is **not** a missing feature. Archive and recreate is the
  answer, and it is deliberate.
