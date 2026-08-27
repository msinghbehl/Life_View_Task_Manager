# 10 — Limits & allowances ("how much is left today")

Status: shipped
Type: wayfinder:grilling
Assignee: msinghbehl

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
  **quantity-valued** and needs a unit (kcal, $, minutes) and many entries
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
- **How consumption gets logged.** Telegram ("spent $12 on lunch",
  "watched 40 min of reels"), web UI, or both? Manual only for v1, or is
  anything derived automatically? Note the categorization overlap: a
  captured expense may be both a consumption entry and an Item.
- **What a breach costs.** A hard stop is meaningless — nothing stops you
  eating. So the breach is soft and recorded. Does it break the streak?
  Spend a shield? Cost XP? (Coordinate with
  [09 — Progression system](../backlog/09-progression-xp-levels.md), which owns the
  magnitudes; this ticket owns whether the event exists.)
- **Is the gauge pace-aware?** "$30 left" vs "$30 left, and it's only the
  8th" are very different signals. Does Remaining account for elapsed time
  in the period, or is it a plain subtraction?
- **Link to Goals.** "Under $200/month on takeaways" plainly serves "Save
  $10k by Dec". Limits should link to Goals many-to-many, consistent with
  D4 — confirm, and decide whether limit adherence feeds Goal progress
  (D3's ladder currently says only linked *Tasks* do).
- **Does the at-least direction exist?** e.g. a 2,000 kcal *minimum*, or a
  7-hour sleep minimum. If yes, that pushes hard toward option (b).

### Settled since this ticket was written

[02 — Categorization](../shipped/02-categorization-life-domain-taxonomy.md)
answers two of the open threads above:

- **A Limit carries exactly one required `Area`**, like every other
  top-level entity (02 D7) — so whichever way the (a)/(b) fork resolves,
  the Area field itself is not in question.
- The "**categorization overlap**" worry — a captured expense being both a
  consumption entry and an Item — is narrowed, not closed. Both would
  carry the same Area, so no *classification* conflict remains; what's
  left is whether one message creates one record or two.
- A **`Leisure`** Area now exists specifically because the screen-time
  Limit needed somewhere to live. This ticket is what forced the sixth
  Area into existence.

Still open here and untouched by 02: the entity fork, naming
(Limit/Allowance/Budget), period nesting, rollover, breach cost, and
pace-awareness.

## Blocks

All of the following need to know Limits exist before they can be
resolved, so they are blocked on this:

- [03 — Backend & data architecture](../shipped/03-backend-data-architecture.md)
  — the schema is missing a whole entity and its consumption log without
  this.
- [05 — View grammar & widget kit](../backlog/05-view-grammar-and-widget-kit.md)
  — the limit gauge belongs to the shared widget kit.
- [11 — The six Area views](../backlog/11-area-views-spec.md) — the gauge
  is the primary widget on Fitness, Financial and Leisure.
- [12 — Dashboard & heatmap](../backlog/12-dashboard-and-heatmap.md) —
  "how much is left today" is a primary daily surface, not a detail.

## Comments

### Resolution — 2026-08-17

Grilled to a decision. Three headline answers: the entity stays
**separate from Habit**, it is called an **Allowance** and carries a
**direction** (Cap or Floor), and its consumption rows are **Entries** —
their own append-only records, which may count against several Allowances
at once.

The question that reshaped everything was the one this ticket listed
*last*. "Does the at-least direction exist?" is not a footnote to the
(a)/(b) fork — it is upstream of it. The ticket's option (a) assumed a
pure ceiling, so `direction` would have been a constant and (a) would have
been trivially right. Once minimums are real, `direction` is a genuine
field and the only live question becomes *where it lives*.

Two arguments then settled the fork against unification:

**Abstinence is not a gap.** The strongest case for the 2×2 was
`binary × at_most` — "no alcohol", "no doomscrolling", the don't-break-
the-chain habit. But a quantity-valued entity already expresses that as
`Cap 0`, where any Entry breaches. Unification's most attractive cell
turns out to be free without it.

**Streaks are a mechanism, not an entity.** The real prize of unifying
was writing streaks and shields once. That is achievable without merging
anything: both shapes reduce to a sequence of period outcomes, and the
streak logic can live over *that*. Against which the costs of merging are
permanent — a Completion is at-most-one-per-date binary domain truth
while an Entry is many-per-period carrying a unit and a magnitude, and
their verdicts arrive at different times. A Habit is *known done* the
moment you log it; an Allowance is *indeterminate until its period
closes*, because the next Entry can still blow it. That is a different
lifecycle, not a different flag.

**Ticket 01 is therefore not amended.** The (b)-wins clause in the
question above does not fire.

---

#### D1 — The at-least direction exists

Minimums are real and first-class: protein ≥ 120 g, sleep ≥ 7 h,
steps ≥ 10 k. They need exactly the machinery a ceiling needs — a
quantity log, a unit, a live gauge — with the comparison flipped. They
are *not* Habits: a Habit answers "did I gym today, yes or no", whereas a
minimum has a magnitude and a partial-progress reading.

#### D2 — Allowance is a fifth entity; Habit is untouched

`Allowance` joins `Item`, `Goal`, `Habit` and the XP `Ledger`. It is
quantity-valued, carries a unit and a direction, and owns its own Entry
log. `Habit` keeps exactly the shape ticket 01 gave it — binary, at most
one Completion per date.

Streak and shield logic is **extracted into shared machinery** that
consumes a sequence of **period outcomes**:

```
met | failed | shielded | paused
```

Each entity decides what produces each outcome — a Habit's period is
`met` when a Completion exists, an Allowance's when the period closed
within bound — and the streak, best, and shield rules run identically
over the resulting sequence. Mechanism sharing, not entity sharing.

Rejected: one `Commitment` entity carrying `measure: binary | quantity`
× `direction: at_least | at_most`. Rejected for the two reasons argued
above, plus the UI cost the ticket already named — one surface serving
both "go do it" and "don't".

#### D3 — Named Allowance, with Cap and Floor

| Term | Meaning |
|------|---------|
| **Allowance** | The entity. A quantity tracked against a bound, per period. |
| **Cap** | Direction `at_most`. Stay under the bound. |
| **Floor** | Direction `at_least`. Reach the bound. |
| **Remaining** | The live gauge. Reads correctly both ways — remaining allowance, or remaining to reach. |

Chosen over **Limit** (the user's own first word) because `direction`
made it wrong for half the cases: "sleep limit 7 h" reads as a ceiling
when it means a floor. Chosen over **Target** because that collides
head-on with `Goal`, which already owns target date and target value.

One consequence, because "protein allowance: 120 g" still misreads: the
UI **leads with the direction word**, not the type name —
*Protein — Floor 120 g*. `Allowance` is what the thing *is* in the
schema, not the label you read each day.

Abstinence ("no alcohol") is expressed as `Cap 0`, where any Entry
breaches. No separate concept.

#### D4 — Unit is a fixed enum carrying precision

| Unit | Precision | Renders |
|------|-----------|---------|
| `USD` | 2 dp | $12.50 |
| `KCAL` | integer | 2200 kcal |
| `MINUTES` | integer | 40 min, 1 h 20 m past 60 |
| `GRAMS` | integer | 120 g |
| `COUNT` | integer | 2 |

Adding a unit is a deliberate code change, which is the right amount of
friction. This keeps the fixed-vocabulary discipline that held in Task_IQ
and that `CLAUDE.md` requires at validation boundaries. Rejected a
free-text unit label (typos silently create parallel units that cannot be
summed) and an `OTHER(label)` escape hatch (in practice everything lands
there — the exact failure mode 02 designed `Unsorted` to avoid).

Note this is a **genuine code enum**, unlike `Area`, which
[LVTM-0003](../../docs/adr/0003-areas-are-extensible-seed-data.md) made
extensible seed data. Areas are yours to invent; units carry arithmetic
and display semantics, so a new one is a code change by necessity.

#### D5 — One period, plus a derived Pace

Each Allowance has exactly **one** period — `day`, `week` or `month` —
**calendar-aligned**, so a monthly one resets on the 1st. One bound, one
breach, one streak.

For periods longer than a day the gauge derives a **Pace** line:

```
Pace = Remaining ÷ days left in period
```

Pace is **informational only**. It is never itself breachable, never
affects a streak, and never appears on a daily Allowance, where elapsed
hours are noise.

This answers two of the ticket's bullets at once, because they were the
same question: a "derived daily allowance" for a monthly budget *is*
pace-awareness. Rejected true nesting (a monthly bound plus a real daily
sub-bound): it doubles breaches, streaks and XP wiring, and produces the
incoherent state of a good day inside a blown month. The useful half of
nesting is recovered by D8 instead.

#### D6 — No rollover in v1

Every period starts clean at the full bound. Unspent allowance does not
carry forward.

The decisive argument was not motivational but **derivational**.
Everything in this system derives from append-only logs, and backdated
Entries are routine — you forget Tuesday's lunch and add it Thursday.
Without rollover, periods are **independent**: a backdated Entry can only
change the verdict of the period it lands in. With rollover, period N's
bound depends on N−1's leftover, so one backdated Entry silently rewrites
every later period's Remaining, verdict and streak in a cascade.

It also keeps the felt restriction sharp, which is the stated purpose of
the whole feature. If you genuinely want a bigger month you edit the
bound; that change applies going forward and is visible.

Floors would never have rolled over regardless — carrying a protein
deficit forward is punitive and physiologically wrong.

#### D7 — Entry is its own record, never an Item

An **Entry** is an append-only row on an Allowance: amount, unit, date,
optional note. It is **not** an `Item` and never appears in the capture
inbox or the Open Loop view.

Rejected a fourth Item type. `Item`'s three types are *will do / might do
/ just know*, and a logged expense is none of the three; adding a fourth
would reopen ticket 01's type decisions. Entries are also high-volume —
several a day — and would drown the inbox you use for actual tasks.
Rejected dual-write (an Entry *and* a linked Note): two records per
capture that drift, and every edit has to decide which it touches.

This closes the "categorization overlap" that
[02](./02-categorization-life-domain-taxonomy.md) narrowed but left open.
One message creates **one** record.

**Capture surfaces**: both. Telegram for the fast mid-day "spent $12 on
lunch", the web UI for corrections and backdating. **Manual only in v1** —
no bank feed, no Apple Health. Both carry real ongoing cost and
integration surface, and neither is needed to prove the gauge works.

#### D8 — Entry → Allowance is many-to-many

One Entry links to one *or more* Allowances and counts **fully** against
each. A $12 lunch can hit both a $200/month `Frivolous` Cap and an
$80/month `Takeaways` Cap.

This mirrors ticket 01's D4 exactly — *"a Task serving two Goals counts
toward both their percentages, so Goal progress is not a partition of
effort."* Allowance consumption is likewise **not a partition of spend**.

It also recovers the useful half of the nesting rejected in D5:
sub-allowances work without a hierarchy to model, render or cycle-check.
The cost is accepted — the bot may have to resolve a set rather than a
single target, and one Entry can fire two breaches at once.

#### D9 — Breach fires on crossing; the verdict settles at close

The two directions are asymmetric and cannot share one rule:

- A **Cap** breach is knowable mid-period — you cross 2200 kcal at 19:04
  with five hours of day left. The breach **fires at that moment**, the
  gauge goes **negative and keeps counting**, and that is the only moment
  a nudge can still change the outcome.
- A **Floor** has no mid-period event. You can always still eat more
  protein, so it simply settles at close.

The **streak verdict settles at period close** for both, honouring ticket
01's precedent that a period breaks a streak only once it has *closed*.

**Overshoot magnitude is recorded on the period**, but the breach is
**binary for streak purposes** — $1 over and $100 over both break it.
Whether XP loss *scales* with overshoot belongs to
[09 — Progression](../backlog/09-progression-xp-levels.md); this ticket only
guarantees the event exists and the magnitude is available to price.

There is deliberately **no hard stop**. Nothing can stop you eating, so
pretending otherwise would make the gauge dishonest.

#### D10 — Per-Allowance shield pool, strictly separate

Each Allowance earns and holds its **own** shields on the same curve as a
Habit: at streak 10, 25, 50, 100 and every 100 after, hold at most **two**,
**auto-spent** when a period closes breached, announced when it happens,
streak **held not advanced**.

The pools are **strictly separate** — a blown calorie day can never burn
the shield protecting a gym streak. This extends the same firewall
[09](../backlog/09-progression-xp-levels.md) already insisted on for overdue
Goals. Rejected a single global pool for exactly that reason: one
careless week would drain the cushion around a 90-day streak you care
about far more.

**Overshoot is still recorded on a shielded period.** This matters
because of a hazard unique to Caps: since the breach is known at 19:04
but the shield spends at midnight, you can spend the evening knowing you
are both already over *and* already covered — a licence to write off the
day that a Habit shield never grants, since a Habit shield only ever
covers something that simply did not happen. Recording the magnitude
means the write-off leaves a mark even when the streak survives.

**Pause** carries over from ticket 01 unchanged: a paused period is never
due, so a holiday neither breaks nor extends an Allowance streak.
Distinct from a shield — a Pause means nothing was expected.

#### D11 — Allowances link to Goals, but do not move the percentage

Allowances link to Goals **many-to-many**, consistent with D4, and appear
on the Goal as *what serves it* — the same treatment Habits get.

Adherence does **not** feed Goal progress. Ticket 01's D3 ladder is
untouched. The honest reason: "eleven months under $200 on takeaways" has
no principled conversion into "% of $10k saved", and inventing an
exchange rate makes the headline number lie.

#### D12 — Exactly one Area, inherited from 02

Every Allowance carries exactly one required **Area**, per
[02](./02-categorization-life-domain-taxonomy.md) D1/D7 — with the
wording updated for the rename (02 says "Limit"). Cross-area reach comes
through the Goal link of D11, shown as *contributing*, never a second
tag. `Leisure` exists as an Area specifically because the screen-time
Allowance needed somewhere to live.

---

### Downstream effects on other tickets

- **[03 — Backend & data architecture](../shipped/03-backend-data-architecture.md)**
  — unblocked. Gains a fifth entity plus a join: `Allowance`
  (area, unit, direction, amount, period, active), `Entry`
  (amount, occurred_on, note), and an **Entry↔Allowance join** per D8.
  Period outcomes and Remaining are **derived**, never stored, per
  [LVTM-0001](../../docs/adr/0001-derive-dont-store-counters.md). The
  shared period-outcome machinery of D2 is a real module it must place.
- **[05 — View grammar & widget kit](../backlog/05-view-grammar-and-widget-kit.md)**
  — unblocked. The gauge is a widget-kit primitive with four states:
  under bound, at bound, breached (negative, keeps counting), and
  shielded. It must render Cap and Floor from one component and show Pace
  only on multi-day periods.
- **[11 — The six Area views](../backlog/11-area-views-spec.md)** — unblocked. The
  gauge is the primary widget on Fitness, Financial and Leisure.
- **[12 — Dashboard & heatmap](../backlog/12-dashboard-and-heatmap.md)** —
  unblocked. Needs a rule for how many gauges the dashboard shows before
  it becomes wallpaper, and how a breached Allowance ranks against an
  overdue Goal for attention.
- **[09 — Progression](../backlog/09-progression-xp-levels.md)** — gains two new
  earn/loss sources to price: an Allowance period closing `met`, and a
  breach. The magnitude of the overshoot is available to price against
  but D9 keeps the streak verdict binary. The shield firewall of D10 is
  now a three-way separation: Goals, Habits, Allowances.
- **[04 — Telegram bot evolution](../backlog/04-telegram-bot-evolution.md)** — the
  classifier gains an Entry branch, which must extract an amount, resolve
  a unit against D4's enum, and resolve a **set** of target Allowances per
  D8. It must be able to abstain, as 02 established.
- **[07 — Notifications](../backlog/07-notifications-motivational-nudges.md)** —
  the D9 crossing event is a new push trigger, and it is the first one
  that fires at an unpredictable moment rather than on a schedule. That
  is precisely what **TIQ-0003** warned about; 07 owns the call.

### Graduated fog

Two questions these decisions made specifiable, moved to the map's
**Not yet specified**:

- **Entry target disambiguation.** D8 lets one Entry hit several
  Allowances, and D4's enum means several Allowances can share a unit. So
  "spent $12 on lunch" may be genuinely ambiguous between `Frivolous` and
  `Takeaways`. Does the bot ask, guess and let you correct, or default to
  all matching Allowances? Graduates once
  [04](../backlog/04-telegram-bot-evolution.md) fixes the capture dialogue.
- **Whether Pace earns a nudge.** D5 made Pace a derived display figure.
  Whether falling behind pace is *pushed* at you — the "$30 left and it
  is only the 8th" warning — is a notification decision, not a modelling
  one. Graduates once [07](../backlog/07-notifications-motivational-nudges.md)
  fixes the nudge budget.
