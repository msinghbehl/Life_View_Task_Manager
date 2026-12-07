# 15 — Versioning the counterfactual

Status: shipped
Type: wayfinder:grilling
Assignee: msinghbehl (agent session)

Found by [12 — Dashboard, Daily view & calendar heatmap](./12-dashboard-and-heatmap.md)
(D10). ⚠️ **This is a correctness bug in shipped decisions
[09](./09-progression-xp-levels.md) and
[10](./10-limits-and-allowances.md)**, not a new feature.

## Question

**Which columns must be versioned so that changing a commitment does not
silently rewrite the past — and what should a change do to a run in
progress?**

## The bug

[09 D7](./09-progression-xp-levels.md) stated the governing
principle:

> **anything that prices the counterfactual is versioned, never overwritten**

and applied it to two tables:

```
xp_rates       { id, event, xp, effective_from }
entity_weights { id, entity_type, entity_id, weight, effective_from }
```

It stopped one field short. Its own formula is

```
habit_award(period) = base × required_completions(period) × weight
```

— it versioned the **multiplier** and left the **quantity** mutable.

- [10](./10-limits-and-allowances.md)'s schema is
  `Allowance (area, unit, direction, amount, period, active)` — a plain,
  overwritable `amount`. Tighten a calorie Cap from 2400 to 2100 and **every
  past period is re-judged against a bound that did not exist then**: the best
  streak collapses, months of heatmap redraw as failure, and last March's
  forgone XP jumps.
- A **Habit**'s schedule (weekday-set or N-per-week, per 01 D5) is likewise a
  mutable column. Change 3×/week to daily and `required_completions` for last
  March recomputes as 7.

⚠️ [LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md) makes this
**worse rather than better**. Because no verdict is stored, there is no stored
outcome shielding history — every past judgement is recomputed against
today's configuration on every read. This is
[LVTM-0011](../../docs/adr/0011-measured-goals-fold-a-reading-log.md)'s
founding bug exactly — *"the one column where writing a new fact destroys the
old one"*, a hard delete wearing an `UPDATE` — one table over.

[12](./12-dashboard-and-heatmap.md) D10 is what made it visible:
`mark(day) = satisfied ÷ required` means you would literally **watch your
record redraw** after editing a Cap.

## What must be settled

- **Which columns.** Candidates: a Habit's schedule kind and value; an
  Allowance's `amount`, `direction`, `period` and `anchor_weekday`; a Goal's
  `target_value` and `start_value` (13). `active` and cosmetic fields like the
  name almost certainly do not qualify. The test to apply is 09 D7's own:
  *does it price or judge the counterfactual?*
- **The shape.** 09 already has the pattern —
  `{ …, effective_from }`, append-only, looked up **as-of-the-date**. Does
  each entity get its own versioned side-table, or is there one
  `entity_config_versions` table? Note the repo's rule that a lookup must
  never be as-of-now.
- ⚠️ **What a change does to a run in progress.** If you tighten a Cap
  mid-month, is the current period judged at the old bound, the new one, or
  split? 10 made the period the unit of verdict, so a mid-period change has no
  obvious home. This is the genuinely undecided part; the rest is mechanical.
- **Whether a streak re-folds historically at all.** 01 makes `best_streak`
  the single stored exception, so a re-fold that lowers the live streak cannot
  lower `best`. Confirm that is the intended asymmetry rather than an accident.
- **Whether an edit should be refused instead.** 09 D7 rejected freezing
  weight at creation (the `Anchor` treatment) because *"a misjudged weight is
  then unfixable without restarting the Habit and losing its streak"* — the
  same argument presumably applies here, but it should be made rather than
  assumed.
- **How the UI communicates it.** A gauge whose bound changed on the 14th has
  two truths in one month. 12 D15 already refuses to encode extra states in a
  heatmap cell, so this probably surfaces on the day-detail tap.

## What is *not* in question

- The principle itself. 09 D7 settled it; this ticket only applies it fully.
- Storing derived outcomes as a shortcut.
  [LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md) forbids it,
  and versioning the **inputs** is the fix that keeps the fold pure.

## Blocks

Nothing on the map's critical path, but ⚠️ it is a **correctness** ticket:
shipping v1 without it means the first time you retune a Cap or a Habit, your
history changes underneath you.

## Sibling — [16](./16-backdating-cannot-restore-xp.md), found by 14

⚠️ **Read these two together before resolving either.** 16 is the same
tension from the other side:

| | Wrong because | |
|---|---|---|
| **15** | mutable **configuration** is re-read against frozen history | the fold moves |
| **16** | a frozen **Ledger row** outlives the fact it recorded | the history moves |

Both are *"the one column where writing a new fact destroys the old one"*
([LVTM-0011](../../docs/adr/0011-measured-goals-fold-a-reading-log.md)) in
different tables. It is not yet clear whether they are one decision or two —
the answer may be that the economy needs a single stated position on
**repair** rather than two point fixes. That question is on the map under
*Not yet specified*.

One useful datum from [14](./14-checkin-stake-ranking.md):
[LVTM-0023](../../docs/adr/0023-stake-is-a-tier-not-a-magnitude.md)'s stake
magnitude was chosen partly *because* it sums booked Ledger rows rather than
reading `xp_rates` — making it the one economy read immune to this ticket.
Whatever 15 decides must not break that property.

## Comments

### Resolution — 2026-08-30

The ticket asked *which columns* and expected the rest to be mechanical. Two
things turned out otherwise: the field list was **wrong in both directions**,
and the part the ticket called mechanical — the shape — was the easy half,
while the part it called *"the genuinely undecided part"* dissolved rather
than being answered.

Recorded as
[LVTM-0024](../../docs/adr/0024-anything-the-closed-period-fold-reads-is-versioned.md)
(what is versioned, and when a change lands) and
[LVTM-0025](../../docs/adr/0025-a-correction-differs-a-backfill-completes.md)
(what may move a closed verdict, and what that does to `best_streak`).

---

### D1 — A change lands at the next boundary; a period keeps one verdict

The ticket's genuinely open question was what a mid-period change does. Three
answers were on the table and the winning one **splits the bound, not the
period**:

```
tighten a monthly Cap 2400 -> 2100, edited the 14th

  bound = 2400 × (14/30) + 2100 × (16/30)
        = 2230
        = one number, one verdict, one heatmap mark
```

Splitting the *period* was the initial instinct and it breaks three shipped
things at once: one month contributes two outcomes to the streak, a day-grid
cell that [LVTM-0022](../../docs/adr/0022-the-heatmap-is-the-economy-drawn.md)
defines as one mark per day holds two verdicts, a daily Cap edited at 3pm
pro-rates calories by the hour, and an N-per-week Habit gets a fractional
`required_completions` that 09 D7's `base × required_completions × weight`
cannot take. Blending the bound keeps 10's period-as-unit-of-verdict intact
and everything downstream unchanged in shape.

It also buys an anti-gaming property free: **raising a Cap late in a period
cannot un-breach the days already lived**, because the rescue is capped at the
remaining days' share. Judging the whole period at the new bound — the obvious
"apply it now" answer — would have let you buy back a bad month.

**The edit day itself always falls on the old value**, so `effective_from` is
the edit day + 1. Otherwise tightening to 2100 at 3pm having logged 2200
fires a **Breach** receipt (04 D7 fires on crossing) for calories that were
compliant when you ate them — this ticket's exact wrongness, one day wide. On
a daily Allowance that is a wait of at most 24 hours, the shortest the system
can offer.

Rejected: immediate whole-period re-judgement (punishes the pre-edit days,
and lets a loosening edit erase a breach); splitting the period (above);
suppressing the edit-caused breach (a second rule with a condition to
evaluate, and the day still settles `failed`, you just are not told).

### D2 — The test: a field is versioned iff `satisfied ÷ required` reads it

Following 07's lesson that **a rule defends itself while a list must be
defended forever**, the output is a test, not a column list.

09 D7's own test — *"anything that **prices** the counterfactual"* — is too
narrow, and the ticket inherited that narrowness. Widening *prices* to *is
read by the closed-period fold* catches three fields the ticket never listed,
and they are the severe ones, because they do not re-price history, they
**erase** it:

| Field | Was | What it does today |
|---|---|---|
| `Habit.state: Active\|Paused` | mutable column (01) | pause today → every past period becomes not-due; heatmap greys backwards, March's forgone XP vanishes |
| `Allowance.active` | mutable column (10) | the same, permanently |
| `Task.due_date` | mutable column | move Monday's missed Task to Friday → the miss heals; do it to every missed deadline and your record is spotless |

⚠️ **The bug therefore reaches [01](./01-domain-model-task-goal-habit.md), not
just 09 and 10** — and `Habit.state` is the worst instance in the system,
since it decides whether a period was due *at all*.

Phrasing the test against 12 D10's shipped formula rather than inventing a
criterion means that, since LVTM-0022 makes the heatmap and the economy **one
fold rendered twice**, one test covers the verdict *and* the price and they
cannot drift apart. It also **excludes** cleanly, with no judgement call:
`area` is not read by the fold, so re-filing a Habit re-files its history —
which is what filing means — and a Goal has no closed periods, so versioning
`target_value` protects nothing while blocking a legitimate edit. The Goal
review cadence falls out too: reviews do not appear in `required(day)` and
there is no `review_completed` row in 09's rate table, so a cadence change
touches only the live `Stalled` flag.

Rejected: 09 D7's wording unchanged (misses all three above); *anything
non-cosmetic* (versions `area` and `target_value`, buying nothing and breaking
re-filing).

### D3 — Blendable → versioned; non-blendable → refused

D1's blend rule does a second job as the sorting criterion, so no new test is
needed:

```
VERSIONED (blends)              REFUSED (cannot blend)
  Allowance amount                Allowance direction  Cap <-> Floor
  Habit weekday set               Allowance period     day <-> month
  Habit N-per-week                Habit schedule_kind  set <-> N/wk
```

A period is judged as a Cap or as a Floor, never as 2230-as-both. There is no
blend because there is no continuity to preserve: a streak spanning a Cap
phase and a Floor phase, or day-periods and month-periods, is not a number.
Refused means **archive and create a new commitment** — zero code, being *not
editable in v1* plus an archive action already needed.

This does not reintroduce what 09 D7 rejected when it refused to freeze
`weight` at creation (*"unfixable without restarting the Habit and losing its
streak"*): every retune that argument protects — the bound, the weekday set,
the weekly count — is versioned. Only the three that change *what a period is*
are refused.

⚠️ **A useful consequence**: because `schedule_kind` is refused, a Habit can
never acquire or change an **Anchor**, so CONTEXT's *"set once at creation and
never moved"* survives untouched. Had `schedule_kind` been versionable, the
anchor would have had to move onto the version row, and the period grid would
slide underneath a live streak — with a Wed–Sat gap at the changeover
belonging to no period at all.

### D4 — Pause is a dated log; `active` becomes `archived_from`

Both qualify under D2 but fit neither D3 treatment: you cannot refuse a pause,
and blending one gives fractional requirements. They are dropped as columns
instead, because **neither was ever configuration**:

```sql
pauses { id, entity_type, entity_id, start_date, end_date?, voided_at? }

Habit:      state  -> dropped
Allowance:  active -> archived_from DATE
```

A pause is an **interval**, append-only and voidable like an Entry, so a
second holiday can never erase the first. An open-ended row is *paused
indefinitely*. Deactivating is a **date**, so the commitment stops being due
from that day and stays due before it.

⚠️ **A partially-paused period closes `met` if it was met, else `paused`.** A
Pause means nothing was ever expected (01 D6), so it must never cost a period
already earned — pause a 3×/week Habit on Wednesday having already gone three
times and the week still closes `met`.

Rejected: versioning `state` uniformly (nothing pairs the paused and active
rows, so a half-entered pause is an indefinite one); `paused_from` /
`paused_until` columns on the entity (one interval per column set, so your
second holiday overwrites the first — **this ticket's own bug, inside the fix
for it**).

### D5 — A Task's `due_date` is versioned, with no ceremony

A future due date moves freely — nothing has closed, so nothing is rewritten.
Once the day has closed, the version in force *on that day* still says it was
due, so the miss sticks permanently and the forgone XP stays priced.

No written reason, no `slip_count`, no 3-move cap: that is Goal ceremony on
the highest-volume action in the app. *"Moved 6 times"* is a **fold over the
version chain**, LVTM-0006-compliant and worth showing on the Task.

Rejected: the full Extend treatment (friction on 'call the dentist'); freezing
a lapsed due date (forces delete-and-retype for the most common case there is,
losing the capture date, the Goal link, notes and Area).

### D6 — One typed side-table per field-group

```sql
allowance_bounds { id, allowance_id, amount,         effective_from }
habit_schedules  { id, habit_id,     schedule_value, effective_from }
task_due_dates   { id, task_id,      due_date,       effective_from }
pauses           { id, entity_type, entity_id, start_date, end_date?, voided_at? }
```

Follows the precedent 09 D7 set by choosing two typed tables over one generic
one. Rejected a generic `entity_config_versions`: its single `value` column
cannot be INTEGER and TEXT at once, so a scaled-integer amount round-trips
through TEXT — precisely where
[LVTM-0007](../../docs/adr/0007-amounts-are-scaled-integers.md)'s banned float
creeps back in — and with no ORM (03) every fold pivots rows into columns by
hand. Rejected SCD-2 on the entity row: Completions, Entries and Ledger rows
point at `habit_id`, so every foreign key breaks or needs a second identity
key, undoing [LVTM-0002](../../docs/adr/0002-stable-ids-and-soft-delete.md).

**The invariant to hand forward**: *if the fold reads it, it is not a column
on the entity.* The entity row keeps identity and cosmetics — D2's test
restated as a schema rule.

### D7 — Correcting a version is an in-place UPDATE

Versioning creates a mirror-image failure the ticket did not anticipate: you
typed `2400` meaning `240`, and appending a new version fixes the future while
leaving three months judged against a bound that never existed. **The typo is
now permanent** — 09 D7's stated reason for rejecting the frozen-`weight`
treatment, one table over.

A version row is therefore **edited in place**. The fold returns identical
numbers whether you edit in place or void-and-reappend; the only difference is
whether the old value stays recoverable, and in a single-user system with no
audit requirement that is cheap.

⚠️ **The weight lands entirely on the UI, and it must be honoured.** An
in-place edit and an append are indistinguishable at the point of use:

- **Superseding is the default** — the ordinary edit form appends at edit-day
  + 1 and says so plainly (*"takes effect tomorrow, 31 Aug"*). Misclicking
  gets the harmless outcome.
- **Correcting is a separate, quieter action** on the version-history strip
  (*"this was wrong"*), against a specific row.
- **Never infer which was meant.** A threshold deciding `2400 → 240` "looks
  like a typo" is a tuned number making an irreversible choice about your
  history — and it is wrong for anyone genuinely cutting hard.

### D8 — Best re-folds and can fall on a correction, never on a backfill

The ticket asked whether the streak re-folds historically at all, and whether
`best_streak`'s asymmetry was intended or accidental. After D1–D7 the question
narrows: an ordinary retune never touches a closed period, so only two acts
can, and they make **different claims about reality**.

```
CORRECTION  "it was never 2400"        -> the record was never real
                                       -> Best re-folds, may FALL
BACKFILL    "I went Monday, logging
             it Tuesday"               -> the record WAS real
                                       -> Best is HELD
```

The second half is not a courtesy. 14 D1 made a Cap backfill able to turn a
`met` period into a breach, so a falling Best would mean **logging yesterday's
forgotten dinner costs a 200-day record you genuinely earned**. 09 D8 refused
to price overshoot for exactly this reason — *"scaling the hit by overshoot
taxes accurate logging, and the whole system runs on honest logs"* — and 13 D5
refused to streak body weight on the same grounds. Third gauge, same failure.

⚠️ `best_streak` therefore stays LVTM-0006's single stored exception and is
**not** `max(fold)`. Making it a pure fold was tempting — the column could be
deleted and 01's exception clause struck — but it taxes honest logging, so the
exception stays and now has a stated rule for when it moves.

### D9 — This ticket states the repair boundary; 16 prices it

The map's fog asked whether 15 and 16 are one decision or two. They are two,
and this ticket supplies what
[16](./16-backdating-cannot-restore-xp.md) said it lacked: a **named
author** for the repair write.

Before this ticket, *"what moves history"* was an open set — any config edit,
any pause, any due-date change, any backdate. It is now closed at **two acts,
both explicit user writes** that a compensating Ledger row can ride. 16 stops
being open-ended and becomes two priced cases.

Resolving both together was rejected: 16 carries four open sub-questions of
its own (the compensating row's rate, a restored streak crossing an unawarded
milestone, LVTM-0012's Level never falling, and whether repair needs a
staleness bound), which is past one session.

---

### Follows directly, without a decision

- **The day-detail tap shows the configuration in force that day.** 12 D15
  already refuses to encode extra states in a heatmap cell and already puts
  overshoot on tap; the bound or schedule that governed the day goes to the
  same place. No new surface.
- **The version-history strip is not optional.** D7 puts correction there, and
  it is the only honest way to read a streak that spans a retune.
- **Every lookup is as-of-the-date, never as-of-now** — LVTM-0013's existing
  rule for `xp_rates` and `entity_weights`, now covering the quantity too.

### What this ticket amends in shipped work

| Ticket | Amendment |
|---|---|
| [01](./01-domain-model-task-goal-habit.md) | `Habit { state: Active\|Paused }` **dropped** — replaced by the `pauses` log (D4). `best_streak` keeps its stored-exception status but gains a re-fold rule (D8). |
| [09](./09-progression-xp-levels.md) D7 | Its principle **widens** from *prices the counterfactual* to *is read by the closed-period fold* (D2). Its two tables are unchanged and correct. |
| [10](./10-limits-and-allowances.md) | `Allowance (area, unit, direction, amount, period, active)` → `amount` moves to `allowance_bounds`; `active` becomes `archived_from` (D4/D6). `direction` and `period` stay on the row and become **non-editable** (D3). |
| [12](./12-dashboard-and-heatmap.md) D10 | `required(day)` now reads **as-of-the-date** configuration. LVTM-0022's caveat — *"until 15 lands, this fold is not stable over configuration changes"* — is **discharged**. |
| [14](./14-checkin-stake-ranking.md) | Untouched, as predicted: LVTM-0023's magnitude sums booked Ledger rows rather than reading `xp_rates`, so it never reads a versioned field. The property holds. |

### Schema additions

Four new tables; **two columns removed** from existing entities and one
replaced.

```sql
allowance_bounds { id, allowance_id, amount,         effective_from }
habit_schedules  { id, habit_id,     schedule_value, effective_from }
task_due_dates   { id, task_id,      due_date,       effective_from }
pauses           { id, entity_type, entity_id, start_date, end_date?, voided_at? }

-- removed: habit.state, allowance.amount
-- replaced: allowance.active -> allowance.archived_from DATE
```

Nothing derived is stored; LVTM-0006 holds, with `best_streak` still its one
stated exception.

### Downstream effects on other tickets

- **[16](./16-backdating-cannot-restore-xp.md)** — materially
  narrowed. Its *"why it is not obviously fixable"* section listed *write a
  compensating row* as needing an author; D9 supplies one, and the set of
  repair acts is closed at two. Its *fold XP from the log instead of banking
  it* option is now **struck**: that reverses 01 D13 and reopens everything
  this ticket settled.
- **[06 — UI mockups](./06-ui-mockups.md)** — gains two required
  surfaces: the **version-history strip** on a Habit/Allowance/Task (D7), and
  the edit form's plain statement of when a change takes effect (D1). Both are
  small, and both are load-bearing rather than decorative.
