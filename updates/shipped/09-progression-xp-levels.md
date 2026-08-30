# 09 — Progression system: XP, levels & penalties

Status: shipped
Assignee: msinghbehl
Type: wayfinder:grilling

## Question

How is the XP / levelling economy tuned?

[01 — Domain model](./01-domain-model-task-goal-habit.md) fixed the
*shape* of this subsystem and deliberately left the *economy* open. Already
decided, and not up for renegotiation here:

- It exists, it is **global and single-number** (one XP total, one level
  across the whole system — not per-domain, not per-goal).
- It is backed by an **append-only ledger** with the XP delta baked in at
  award time; total and level are derived by folding it. Retuning therefore
  affects future events only.
- It **layers on top of** the structural rules (goal `slip_count`, required
  extension reason, 3-extension hard cap) rather than replacing them.
- The habit **shield** economy is separate and stays separate — an overdue
  Goal must never burn a Habit's shields.

What this ticket must settle:

- **Earn sources and rates.** Which events emit XP, and how much? Candidate
  sources: Task completed (weighted by priority?), Habit period completed,
  Habit streak milestone reached, Goal achieved (weighted by how long it
  ran, or by slip_count?), Open-ended Goal review completed on time.
- **Loss sources and magnitudes.** Goal overdue (one-off, or accruing per
  day?), each extension (flat, or escalating like the shield curve?), Goal
  marked Missed, Habit streak broken, Open-ended Goal review missed.
- **The level curve.** Linear, or escalating like the shield thresholds
  (10/25/50/100)? How many levels, and does the curve ever flatten out?
- **Can levels be lost?** Does XP loss demote you, or does level ratchet
  upward with only XP moving down? A demotion is the sharpest penalty
  available but also the most discouraging.
- **Does XP decay?** Idle weeks costing XP would keep the number honest
  about *current* momentum rather than lifetime accumulation — but decay
  punishes holidays, which the Habit `Paused` state deliberately does not.
- **Anti-gaming.** With a single user and self-set tasks, XP is trivially
  farmable by capturing trivial Tasks. Does that matter? Any daily cap?
- **Where it surfaces.** Dashboard only, or also in the Telegram bot and
  notifications? (Coordinate with
  [12 — Dashboard & heatmap](../shipped/12-dashboard-and-heatmap.md) and
  [07 — Notifications & motivational-nudge evolution](./07-notifications-motivational-nudges.md);
  those tickets own the presentation, this one owns the economy.)
- **Per-Area breakdowns — newly possible, not yet decided.**
  [02 — Categorization](./02-categorization-life-domain-taxonomy.md)
  D10 stamps an **Area** on every Ledger entry at award time, so
  "78% of my XP this month was Work" is answerable. The global
  single-number decision above is *unchanged* and still not up for
  renegotiation — but this ticket may now choose to expose per-Area
  *breakdowns* of that one number, and should say explicitly whether it
  does. Note this cuts at the risk named below: a global score is easy to
  ignore, whereas a breakdown showing your `Career` Area earned 4% this
  month is a specific, uncomfortable, actionable fact.

Worth naming the risk up front so the grilling can confront it: in a
single-user tool with no leaderboard and no external audience, an invented
score can become noise you learn to ignore. The design needs a reason the
number stays meaningful to *you*, or the honest answer may be a smaller
subsystem than a full RPG levelling curve.

### Settled since this ticket was written — [10 — Limits & allowances](./10-limits-and-allowances.md)

Two new events to price, and one firewall widened:

- **New earn source**: an Allowance period closing `met` — a day under the
  calorie Cap, a month under the spend Cap, a week hitting the protein
  Floor. Plus Allowance streak milestones, which mirror Habit ones.
- **New loss source**: a **breach** (10 D9). The breach is **binary for
  streak purposes**, but the **overshoot magnitude is recorded on the
  period**, so this ticket *may* price it proportionally if it wants to —
  that choice is deliberately left here, not made there.
- **The shield firewall is now three-way**: Goals, Habits and Allowances
  each keep their own pool (10 D10). An overdue Goal must not burn a Habit
  shield, and a blown calorie day must not burn either.
- Note the timing asymmetry when pricing: a breach *fires* mid-period but
  the period's **verdict settles at close**. Award at close, or the ledger
  can record a loss for a period that a shield then absorbs.

### Settled since this ticket was written — [03 — Backend & data architecture](./03-backend-data-architecture.md)

- **XP total and level are folded from the Ledger on every read**, with no
  stored total and no cache
  ([LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md)). Whatever
  economy this ticket designs, it prices events at award time and never
  writes a running total.
- **Ledger rows are the one thing that is never voidable** (03 D7). Items,
  Goals, Habits, Allowances and Entries all soft-delete; the Ledger is
  economy truth and stays immutable. A "correction" is a new compensating
  row, if this ticket decides corrections exist at all.
- **Amounts are scaled integers** where XP touches money
  ([LVTM-0007](../../docs/adr/0007-amounts-are-scaled-integers.md)); XP
  itself is a plain integer with no unit.
- **Per-Area XP is available cheaply** — every Ledger row already stamps
  its Area (02 D10), and folding by Area is the same query with a
  `GROUP BY`.

## Settled since this ticket was written — [13 — Measured Goals](./13-measured-goal-reading-log.md)

13 created a **Reading** entity and deliberately left its economy open, so
this ticket inherits two questions:

- **Does logging a Reading earn XP?**
- **Is hitting a measured target a Ledger event?**

13 D5's reasoning is a warning worth weighing before answering. It refused to
streak a measured Goal because streaks reward *behaviour* and body weight is
an *outcome* — spending a shield on physiology is incoherent, and streaking a
±2 lb water swing trains you to weigh in at flattering moments. The same
argument transfers: rewarding the **reading** rewards logging, while
rewarding the **movement** rewards your metabolism, and only one of those is
a thing you did.

Note also that a Reading is not an Entry (**LVTM-0011**), so whatever the
Ledger does for Entries does not automatically apply here — it is a separate
pricing decision, not an inherited one.

## Resolution — 2026-08-29

**XP is not a score, it is growth measured from a baseline — so there is no
lifetime total anywhere in the system.** The ticket asked how to tune an
economy and named the risk that would sink it: *"in a single-user tool with
no leaderboard and no external audience, an invented score can become noise
you learn to ignore."* That risk was real, and it was located precisely: a
cumulative counter only ever goes up, so after the first month it carries no
information. Every figure is therefore **windowed** —
`SUM(xp_delta) WHERE ts > baseline` — which is the same fold with different
bounds, and which the append-only Ledger already supported for free.

The reframing came from the user and is sharper than anything the ticket
proposed: *"growth as a human compared to my baseline of today… look back a
month or 6 months or a year and see how far have I come from that time."*
That is a **comparison between two points**, not a counter — and it is the
same shape [LVTM-0011](../../docs/adr/0011-measured-goals-fold-a-reading-log.md)
found one level down, where `start_value` made a measured Goal's progress run
from a baseline instead of from zero. This is that idea applied to the whole
profile. Recorded as
[LVTM-0012](../../docs/adr/0012-xp-is-windowed-growth-from-a-baseline.md).

Windowing paid for itself immediately by **dissolving decay**, one of the
ticket's open questions. The ticket worried that *"idle weeks costing XP
would keep the number honest about current momentum… but decay punishes
holidays, which the Habit `Paused` state deliberately does not."* Under
windowing a lazy month is simply a **smaller window** — you get the honesty
without the punishment, and `Paused` is never contradicted.

The second reframing did the rest. Forgone XP is only definable where a
**schedule said something was due**; run that backwards and it fixes what may
earn. **You can only forgo what you could have earned, and you can only earn
what you could have forgone** — the two views must be mirror images, and
anything paying XP without a forgone twin is a hole in the mirror. That test
landed exactly on the ticket's named exploit ("XP is trivially farmable by
capturing trivial Tasks") and explained *why*: a Habit's schedule, an
Allowance's bound, a Goal's target date and a Task's due date are all
**pre-commitments**; a Task captured and completed in one breath declared
nothing. Recorded as
[LVTM-0013](../../docs/adr/0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md).

The ticket asked whether the honest answer might be *"a smaller subsystem
than a full RPG levelling curve."* It is smaller in machinery and larger in
meaning: no decay, no demotion, no daily cap, no negative-XP tuning table,
no per-Area levels — but one number that answers a question nothing else in
the system can.

---

### D1 — XP is growth from a baseline, with per-Area accounting as a core read

The ticket offered "global single-number" as fixed and asked only whether
per-Area *breakdowns* should exist. Both survive, but the emphasis inverts:
the **breakdown is the load-bearing artifact**, and the aggregate is its
sum. "Your `Career` Area earned 4% of your growth this month" is a specific,
uncomfortable, actionable fact; "you are level 14" is a fact about nothing.

This is exactly what [02](./02-categorization-life-domain-taxonomy.md) D10
bought by stamping an **Area** on every Ledger row at award time, and it
needs no new machinery — folding by Area is the same query with a
`GROUP BY`.

**01 D13's non-negotiable holds unchanged.** *Global and single-number* is a
claim about **scope** — one economy for the whole system, not one per Area
and not one per Goal. Windowing changes the fold's **bounds**; breakdowns
partition the fold's **output**. Neither touches its scope. There is exactly
one XP economy and exactly one level, and **there are no per-Area levels**.

### D2 — Every figure is windowed; there is no lifetime total

Every XP figure in the UI carries a **since** date. The default window is
**30 days**; 6 months, 1 year and all-time are other picks on the same
control. All-time is not a separate concept — it is the window whose
baseline is the first Ledger row.

```
growth(a, b)  =  Σ xp_delta  WHERE ts BETWEEN a AND b
```

Consequences, in order of how much they save:

- **Decay is a non-question** (above). It is not rejected on tuning grounds;
  the mechanism it existed to provide is supplied by the window.
- **A holiday costs nothing.** It shrinks a window rather than subtracting,
  so `Paused` (01 D6) is honoured by the economy without a special rule.
- **Nothing new is stored.** The Ledger is already append-only and
  timestamped ([LVTM-0001](../../docs/adr/0001-derive-dont-store-counters.md),
  01 D13). This is a `WHERE` clause.

Rejected a cumulative headline with windows demoted to a secondary panel,
and rejected showing both as co-headlines. Both keep the ever-climbing
number on screen, which is the specific thing that becomes wallpaper.

### D3 — `Level : XP :: Best : Streak` — the only unwindowed figure

A level is a function of a cumulative total, and D2 removed the cumulative
total from the UI. It survives, on a precedent already in this repo.
[CONTEXT.md](../../CONTEXT.md) defines **Best** as *"the highest streak a
Habit or Allowance has ever reached. Kept forever, so losing a streak never
erases having achieved it."* The level is exactly that for XP: **the
high-water mark you never lose.**

```
level  =  curve⁻¹( Σ xp_delta  WHERE xp_delta > 0 )      -- all time
```

**Coarseness is the entire point.** The reason a raw cumulative counter is
noise is that it ticks constantly and each tick means nothing. A level moves
a handful of times a year, so each move is a genuine event — same underlying
number, and the compression is what makes it informative.

Three of the ticket's questions close here:

- **"Can levels be lost?"** — **No**, and not because demotion is
  discouraging. A high-water mark cannot fall by construction.
- **"Does the curve ever flatten out?"** — see D11; it does not, and it does
  not need to.
- **"How many levels?"** — 100 (D11).

Rejected a **window-derived level**, which would demote you five levels for
a three-week holiday. That is demotion-by-inactivity, the most discouraging
mechanic available, and it breaks the principle `Paused` exists to protect.

The level does **not** carry year-over-year comparison — D2's windowed figure
does, and does it better, because `+7,430 this 6 months vs +5,110 prior` is
self-referencing and needs no ladder.

### D4 — One Ledger, four folds

The three quantities in play are not three tables. They are one append-only
Ledger read four ways, and the split falls out of the **sign of the delta**:

| Fold | Reads | Answers |
|---|---|---|
| **Level** | `Σ Δ>0`, all time | *how far have I come* |
| **Growth** | `Σ Δ`, in window | the headline |
| **Lost** | `Σ Δ<0`, in window | *"the progress I lost"* |
| **Forgone** | due-and-not-met × historical rate | *"what I could have had"* |

**Lost** and **Forgone** are the two honest halves of the view the ticket's
owner asked for. They are genuinely different quantities and neither
double-counts the other:

- A **loss** prices the **destruction of accumulated state**. Breaking a
  gym streak at 34 and at 3 forgoes the same single day, but destroys wildly
  different standing.
- **Forgone** prices the **absence of activity**. It was never in the Ledger
  at all — it is a counterfactual.

That distinction is what justifies losses existing at all, and it is the
reason the flat-penalty design was rejected in D8.

### D5 — Pre-commitment earns; ad-hoc does not

**Earning requires having declared the standard in advance.**

| Earns | Forgone twin |
|---|---|
| Habit period met | period due, not met |
| Allowance period closed `met` | period closed breached |
| Streak / Allowance milestone reached | — *(a bonus, see D7)* |
| Dated Goal `Achieved` | Goal `Missed` / overdue |
| **Dated** Task completed | due date passed, not done |

| Earns nothing | Why |
|---|---|
| **Dateless** Task completed | no schedule ⇒ no forgone twin |
| Idea / Note captured | capture is not growth |
| A **Reading** | see D10 |

This answers **"anti-gaming"** structurally rather than with a cap bolted on
afterwards, and it does so by explaining the exploit rather than blocking it:
trivial-Task farming worked because an `Item` is free to create and
self-graded. It also gives 01's dateless **Open Loop** a clean economic
reading — an open loop is not growth, it is **inventory**.

Note what it does *not* do: a dateless Task is still captured, still
completed, still shown on the Daily view, still counted by every other
surface. It is excluded from **growth**, not from the product.

### D6 — Forgone is derived on read, from a versioned rate table

Forgone XP collides with two settled ADRs at once. It must be priced at
**historical** rates — 01 D13 bakes deltas in at award time precisely so
*"you never wake up three levels lower because a rule changed"* — but the
obvious way to get that is nightly rows, and
[LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md)'s central win
is that *"the nightly job mutates nothing."*

A **versioned rate table** threads both:

```sql
xp_rates       { id, event, xp, effective_from }
entity_weights { id, entity_type, entity_id, weight, effective_from }

forgone(a, b) = Σ over periods due-and-not-met in [a,b] of
                  rate(event, period_start) × weight(entity, period_start)
```

A rate is **configuration** — an input, not a derivative — so storing it
does not store derived state. It earns its keep honestly: realized XP never
needs it, because 01 D13 baked those deltas in. **The table exists solely to
price the counterfactual**, which is the one number that cannot have been
baked in, because nothing happened to bake it at.

Rejected nightly `missed` rows (reverses LVTM-0006; the job stops being a
pure notifier, and one night the VPS is down leaves a permanent
forgone-blind gap) and read-time pricing at today's rates (retuning silently
rewrites what you could have had in every past month).

### D7 — Priced per required completion, times a versioned weight

A flat per-period rate ships a **bug**, not a tuning skew. `CONTEXT.md`
defines a **Period** as *"a scheduled day for a weekday-set Habit, a 7-day
anchored week for an N-per-week Habit"*:

| Habit | Periods/week | Flat 10/period |
|---|---|---|
| Floss, daily | 7 | **70** |
| Gym, Mon/Wed/Fri *(weekday-set)* | 3 | **30** |
| Gym, 3×/week *(N-per-week)* | 1 | **10** |

The bottom two rows are the same commitment expressed two ways, paying 3:1
differently. 01 D5 chose two schedule kinds so a 3×/week gym habit would not
*"show four misses a week"*; a per-period rate smuggles that asymmetry back
in through the economy. **Pricing per required completion removes it** — both
gym forms require three completions a week, so the schedule kind stops
mattering.

```
habit_award(period)      = base × required_completions(period) × weight
allowance_award(period)  = base × 1                            × weight
goal_award               = base × weight
task_award               = base × weight        (weight = priority)
```

**Allowances need no equivalent repair.** A daily Cap closes 30 periods a
month and a monthly Cap closes one, but there is only one way to express a
given Allowance — no dual-schedule ambiguity, therefore no bug. The
frequency difference is real and the **weight** knob tunes it.

**Weight is versioned, not mutable.** A `weight` column overwritten in place
would be exactly the bug LVTM-0011 was founded on: *"the one column in this
schema where writing a new fact destroys the old one"* — a hard delete
wearing an `UPDATE`. Retuning the gym from heavy to standard must not
re-price what you forwent last March. One principle covers both tables:
**anything that prices the counterfactual is versioned, never overwritten.**

Rejected freezing weight at creation (the `Anchor` treatment) — it
guarantees reproducibility, but a misjudged weight is then unfixable without
restarting the Habit and losing its streak.

### D8 — A loss prices destroyed accumulated state; overshoot is never priced

Loss magnitude is **a share of what that streak had banked**:

```
loss = SHARE × Σ xp_delta  WHERE source_id = <entity>
                             AND ts BETWEEN streak_start AND now
```

Self-scaling with no curve to invent, and **self-limiting** — you can never
lose more than the thing was ever worth. Two properties fall out free, which
is the sign the principle is right:

- **A spent Shield means zero loss.** The streak is *held, not advanced*
  (01 D8), so nothing was destroyed. Shields protect XP with no extra rule,
  and 10 D10's three-way firewall is untouched: Goals, Habits and Allowances
  keep separate pools, so an overdue Goal still cannot burn a gym shield.
- **A `Paused` period means zero loss and zero forgone.** Nothing was ever
  due.

**Overshoot is never priced.** This discharges the question 10 D9 handed
forward — *"whether XP loss scales with overshoot belongs to 09."* It does
not, for a reason stronger than simplicity: **scaling the hit by overshoot
taxes accurate logging.** The cheapest way to soften a bad month becomes not
logging the last $40 of it, and the whole system runs on honest logs. That is
13 D5's argument exactly — it refused to streak body weight because doing so
*"trains you to weigh in at flattering moments, which corrupts the very log
the chart reads from."* Same failure, different gauge. It also keeps the
economy no more granular than the streak verdict 10 D9 deliberately kept
**binary**. Overshoot stays recorded on the period and displayed; it is
simply never money.

Rejected flat per-event losses: they erase the streak-3 vs streak-34
difference, which was the only thing a loss could express that forgone XP
could not.

### D9 — You can only lose what you had

D8's formula returns **zero** for a Goal or a Task, because neither banks
anything before completion (D5 pays them only on `Achieved`). That is not a
gap to patch — it is the rule:

**Realized losses attach only to streak-bearing things.** A failed Goal or a
lapsed dated Task registers through the **Forgone** fold — the award it did
not collect — plus its full structural record, which is permanent and
already exists: `Missed` status, `slip_count`, `previous_target_dates[]`,
the 3-extension hard cap.

This is the cleanest statement of the division of labour this whole ticket
converged on: **structure punishes, the economy rewards.** 01 D13 already
argued that *"XP alone cannot do the structural job: you can cheerfully eat
a −20 XP hit and extend the same goal forever"* — and then had XP take a weak
swing at that job anyway. It should not. ⚠️ **This amends 01's prose**; see
*What this ticket amends in 01* below.

Rejected a flat realized loss on top (one failure counted twice, in two
folds displayed side by side, with no principled way to pick the number) and
mirroring the forgone award as a negative (perfectly symmetric in form,
exactly double in effect — achieving pays +400 while missing costs −800).

### D10 — Readings never earn; measured Goals pay on `Achieved`

This discharges both questions [13](./13-measured-goal-reading-log.md) handed
forward, and D5's test answers them without new reasoning.

**A Reading is never a Ledger event.** It has no schedule — 13 D5 explicitly
refused to put one on the Goal, because *"it needs a schedule field on the
Goal to know when a reading is due, and that field is a Habit's schedule."*
No schedule ⇒ no forgone twin ⇒ no earn. That is D5 arriving independently at
13 D5's own conclusion — *"rewarding the reading rewards logging, rewarding
the movement rewards your metabolism, and only one of those is a thing you
did"* — by a completely different route.

**A measured Goal pays on `Achieved`, like any Goal.** `target_value` is a
pre-commitment, so it passes D5 cleanly. But the *moment* matters: the
forgone twin of "Goal achieved" is "Goal missed", and both are **status**
events. 13 D7 already made the crossing *"a prompt, never an auto-close"*, so
the Ledger follows status, not physiology. Pricing the crossing instead would
fire repeatedly as a ±2 lb water swing oscillates across the target.

The payoff: **measured Goals need no special economy rules whatsoever.** To
the Ledger they are simply Goals. And if the weighing discipline itself
should be rewarded, 13 D5 already built the road — a Habit *"weigh in every
Sunday"* linked to the Goal is pre-committed, has a schedule, has a forgone
twin, and earns like any other Habit. Zero new machinery, for the third time
in this lineage.

### D11 — Quadratic curve over 100 levels; the curve is a plateau detector

```
cumulative XP for level n  =  A · n²          (A = 25, tunable)
level                      =  min(100, ⌊√(Σ Δ>0 / A)⌋)
```

The framing is **progressive overload**, and it is a fitness principle rather
than a game one: maintaining the same stimulus stops producing adaptation.
Applied here, **doing the same amount next year as last year should visibly
slow your leveling, because it genuinely is a plateau.**

That gives the curve a job nothing else in the system does. Every other
number rewards output. This one **detects when output has stopped growing** —
the windowed figure reads a steady 13,000/year as fine forever; the curve
reads it as a plateau and says so by slowing.

| Level | Cumulative XP | ≈ at flat output |
|---|---|---|
| 5 | 625 | ~3 weeks |
| 10 | 2,500 | ~2 months |
| 20 | 10,000 | ~9 months |
| 50 | 62,500 | ~5 years |
| 100 | 250,000 | ~19 years |

Cost per level grows linearly — `A·(2n−1)`, so L99→L100 costs **66×** what
L1→L2 did. Early levels arrive fast while continuity is being built; a level
in year ten demands roughly five times the work of one in year one. The
ceiling behaves correctly too: **L100 is reachable in ~19 years at flat
output but far sooner if output actually grows**, which makes the ceiling a
statement about overload rather than about time served.

Rejected **linear** (levels stay comparable, but nothing then expresses
overload); **pure exponential** (L8 at ~255,000 is decades away — the freeze
problem, merely deferred); and **piecewise tiers** (matches the description
literally, but level 21 abruptly costs 4× level 20, a cliff felt on the exact
day it is crossed, at a seam nothing in the domain picks).

### D12 — The recovery coach: LLM, free rein, stored because it cannot be re-derived

The ticket's owner asked for something the ticket did not contemplate: *"tell
me how I can get back on track by maybe doing more or going harder next
month."*

**It is an LLM call over the raw month**, not a computed remedy. The
arithmetic alternative was live and was rejected deliberately: forgone-by-Area,
the trailing average, and what each commitment is worth next month are all
exactly computable, so *"12 gym sessions closes the gap"* could have been
solved rather than generated. Free rein was chosen for what a solver
structurally cannot notice — patterns no formula was written for.

**Where it sits architecturally.** LVTM-0006 says nothing derived is stored;
the converse is that **anything not re-derivable must be**. An LLM's output is
not reproducible, so the note is **written down** — joining the Ledger's
baked-in deltas as the second thing in this system stored precisely because it
cannot be folded back.

```sql
coaching_note { id, period_start, period_end, body, model, created_at }
```

**Generated once at period close and stored**, never regenerated per page
view. ⚠️ **Ongoing cost**: one call per month, negligible against the
existing ~$0.25–1/mo classification budget (04 D9), and it uses the same
OpenRouter default and `OPENROUTER_FALLBACKS` list — no new dependency.

⚠️ **Constraint handed to [12](../shipped/12-dashboard-and-heatmap.md)**: the coach's
figures are **generated, not folded**, so they can disagree with the folds.
12 must render the note as **commentary sitting beside** the authoritative
numbers, never as the figure itself — otherwise the app quotes two different
values for the same month with nothing to arbitrate.

### D13 — The bot reports what your write did; it never lets you browse

[04](./04-telegram-bot-evolution.md) D7's standing default — *"streaks, Goals
and XP are web-only in Telegram, because every text read duplicates a view
05/11/12 are designing and the two then drift"* — is **right about reads and
stays**. But 04 D7 carved its own exception, and that is the seam: write
receipts *"carry the resulting gauge."*

| In chat | Not in chat |
|---|---|
| XP delta + resulting streak on the **write receipt** | `/xp`, `/level`, `/areas` |
| **Level-up** announcement | the Area breakdown |
| Shield earned / spent (01 D8, already required) | the window picker, the coaching note |

A receipt is not a duplicated view — it is the consequence of the write you
just made, generated at that moment, so it **cannot drift**. This keeps
[LVTM-0009](../../docs/adr/0009-bot-records-events-web-configures.md) exact:
the bot records events, and a receipt is part of recording one.

Rejected full read access (reverses 04 D7 and duplicates a view 12 is
actively designing) and total silence (which would also strip the streak
from the receipt, where 04 D7 explicitly wants it, and would let a shield
spend itself unannounced, contradicting 01 D8).

### D14 — The advance-commitment guard, and no daily cap

D5 left one residual: a Task dated *today* and ticked this afternoon. It
closes by reading D5 **strictly** rather than by adding a mechanism —
pre-commitment means the standard was declared **in advance**, so a due date
set this morning for this afternoon was never a commitment at all.

```
a dated Task earns only if its due_date was set on a day
strictly earlier than the completion day
```

⚠️ The honest cost: *"capture 'call dentist' at 09:00 due today, done by
14:00"* earns nothing. It is still captured, tracked, completed and shown —
it simply is not growth.

**No daily cap**, answering the ticket's *"Any daily cap?"*. A cap punishes
exactly the wrong day: the Saturday you did the gym, held every Allowance and
closed four dated tasks is the day you most want counted honestly, and
capping it makes the Area breakdown understate your best days — which is the
one direction the number must not lie in, since D1 makes that breakdown the
load-bearing artifact.

### Base rates and the shape of the tables

Every number below is a **default**, and every one lives in `xp_rates` with
an `effective_from` date. Retuning appends a row; it never overwrites one.

```
base                    5     per award unit
weight                  1 light | 2 standard | 3 heavy   (default 2)

habit_completion        base × required_completions × weight
allowance_period_met    base × 1                    × weight
goal_achieved           100  × weight
task_completed          base × weight               (weight = priority)

milestone_share         20%   of XP banked by that streak, awarded at
                              streak 10 / 25 / 50 / 100 and every 100 after
                              — the same thresholds as shields (01 D7)
streak_break_share      25%   of XP banked by the broken streak

level curve             A = 25,  cumulative XP for level n = A·n²,  cap 100
default window          30 days
```

Milestones and breaks deliberately share one shape — a **share of what the
streak banked** — so neither needs a tuning number of its own beyond its
percentage, and both scale automatically with the weight of the thing being
tracked. Taking a streak to 100 and then breaking it still nets positive; the
break still stings.

At a plausible load (gym 3×/wk heavy, a daily Cap, a daily light Habit, a
4×/wk standard Habit, ~3 dated Tasks/wk, ~4 Goals a year) this yields
**~13,000 XP/year**, which is the figure D11's table is calibrated against.

```sql
-- unchanged: 01 D13 + 02 D10
ledger          { id, ts, source_type, source_id, event, xp_delta, area_id }

-- new: configuration, versioned, never overwritten (D6, D7)
xp_rates        { id, event, xp, effective_from }
entity_weights  { id, entity_type, entity_id, weight, effective_from }

-- new: not re-derivable, therefore stored (D12)
coaching_note   { id, period_start, period_end, body, model, created_at }
```

Three new tables, no new columns on any existing entity, and **nothing
derived is stored** — LVTM-0006 holds without exception.

### What this ticket amends in 01

Recorded as [LVTM-0014](../../docs/adr/0014-structure-punishes-the-economy-rewards.md).

01 D13's structure survives entirely: append-only ledger, deltas baked in at
award time, global and single-number, layered on top of the structural rules.
One line of its prose does not.

> **Economy (motivates):** XP is lost on overdue and on extension.

**It is not.** Under D9, overdue Goals and extensions carry no XP cost at
all — they are punished structurally, by `slip_count`, the permanent
`previous_target_dates[]`, and the 3-extension hard cap. Realized losses
attach only to streak-bearing things, because only those accumulate anything
to destroy.

This is 01's own argument carried to its conclusion rather than a reversal of
it. 01 wrote that *"XP alone cannot do the structural job"* and then had XP
attempt a weak version of that job regardless. **Structure punishes, the
economy rewards** — a clean split, with nothing counted twice.

### What this ticket absorbed and dissolved

- **Decay** — dissolved by D2, not rejected. The mechanism it existed to
  provide (honesty about *current* momentum) is what a window is.
- **Demotion** — dissolved by D3. A high-water mark cannot fall.
- **A daily cap** — dissolved by D5 and D14. The exploit it guarded against
  is closed structurally, at its cause.
- **Flat-vs-escalating extension penalties** — dissolved by D9. There is no
  extension penalty to shape.
- **"Goal achieved, weighted by how long it ran, or by slip_count?"** —
  **refused, both.** Weighting by `slip_count` double-dips on a failure
  structure already punishes permanently; weighting by duration pays you for
  being slow.
- **Per-Area levels** — never on the table. D1 keeps 01 D13's single economy;
  breakdowns partition the fold's output, they do not multiply the economy.
- **Whether an Allowance breach's XP scales with overshoot** (10 D9's
  handoff) — **answered: no** (D8), because it would tax accurate logging.

### Downstream effects on other tickets

- **[06 — UI mockups](./06-ui-mockups.md)** — gains a surface it did not have
  an inventory for: the **growth panel** (windowed total, window picker, Area
  breakdown), the **Lost / Forgone** pair, the coaching-note block, and the
  level marker. Mobile-first matters here — the window picker and a six-row
  Area breakdown are the two things most likely to break on a phone.
- **[07 — Notifications](./07-notifications-motivational-nudges.md)** — three
  new events land on its nudge budget: **level-up** and **milestone reached**
  (both *wins*, joining 13 D7's target-reached), and the **coaching note at
  period close**, which is the first push in the system whose body is
  LLM-written — squarely inside the territory TIQ-0003 reopened. D13 already
  fixes that shields and level-ups are *announced*; 07 owns everything else.
- **[08 — Migration](../shipped/08-migration-phased-cutover-plan.md)** — the Ledger
  starts **empty** at cutover; Task_IQ has no XP to migrate. That is not a
  gap, it is the design: the baseline this whole economy measures growth
  from is literally the day the new system starts. No backfill, and
  backfilling would be wrong — it would price history at today's rates,
  which D6 exists to prevent.
- **[11 — The six Area views](./11-area-views-spec.md)** — per-Area XP is a
  natural widget, and it is **scope-bound like every other one** (05's
  rules), so the generic layout renders it unprompted. That sharpens 11's
  central question again rather than answering it.
- **[12 — Dashboard & heatmap](../shipped/12-dashboard-and-heatmap.md)** — owns the
  growth panel and the recovery view, and inherits **D12's hard constraint**:
  the coach's numbers are generated, not folded, and must never be rendered
  as the authoritative figure.
- **[01 — Domain model](./01-domain-model-task-goal-habit.md)** — shipped;
  amended in prose only, as recorded above. Its structure is untouched.
- **[10 — Limits & allowances](./10-limits-and-allowances.md)** — shipped;
  its D9 handoff is discharged (overshoot never priced) and its D10 shield
  firewall is confirmed unchanged, now with the added property that a spent
  shield zeroes the XP loss too.
- **[13 — Measured Goals](./13-measured-goal-reading-log.md)** — shipped;
  both questions it deferred are answered in D10, and its D5 reasoning was
  independently reconfirmed rather than merely honoured.


---

## ⚠️ Settled since — [16 — Backdating restores the streak but not the XP](./16-backdating-cannot-restore-xp.md)

**The `ledger` table is deleted. XP is a fold**
([LVTM-0026](../../docs/adr/0026-the-economy-is-a-fold-not-a-ledger.md)). The
economy this ticket designed is unchanged in every respect that matters — the
windowing, the four reads, the earn/forgone mirror, the pricing, the loss rule,
the Level curve — but it is now computed rather than booked.

**This ticket wrote the sentence that dissolved its own storage layer.** D6 said
`xp_rates` *"exists solely to price the counterfactual, which is the one number
that cannot have been baked in."* ⚠️ **That is now wrong in the useful
direction**: as-of-the-date lookup prices *everything*, so the baked delta was
defending against a threat `effective_from` had already killed. What it kept was
its cost — a frozen number about a fact that can still move, which is 16's bug.

Three specific corrections:

- **D4's *"one Ledger, four folds"* → *no Ledger, four folds.*** Level, Growth,
  Lost and Forgone are unchanged in definition and now share one code path with
  Forgone, branching on `met`
  ([LVTM-0013](../../docs/adr/0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md)'s
  mirror made literal).
- ⚠️ **The *"award at close"* author hole dissolves.** This ticket said *"award
  at close, or the ledger can record a loss for a period that a shield then
  absorbs"*; 03 D8 says *"the nightly job mutates nothing"*; and
  [14 D1](./14-checkin-stake-ranking.md) found the collision — an **unlogged Cap
  day closes `met` and earns XP with no user write anywhere**, so that row had
  nobody permitted to write it. Under a fold nothing is written at close and the
  contradiction stops existing.
- ⚠️ **D12's coaching note now regenerates on repair.** It stays the one stored
  artifact — but it is no longer *"the second thing written down because it
  cannot be re-derived"*, it is the **only** one. A Correction or Backfill
  touching its period queues a regeneration async (so 04 D7's receipt still
  lands immediately) and **appends** a new note for that period rather than
  replacing the body.

**D3's Level gains one exception**: it can fall on a **Correction**, because
`Σ Δ>0` is now a fold. The peak is stored as `xp_high_water`
([LVTM-0027](../../docs/adr/0027-high-water-marks-are-stored-folds-are-not.md)),
held on a Backfill, re-folded on a Correction — LVTM-0025's `best_streak` rule
applied unchanged. The XP is stored rather than the integer level, so D11's `A`
stays tunable.

⚠️ **D6/D7's versioned tables are now load-bearing for realized XP**, not just
the counterfactual. Overwriting a row instead of appending one no longer merely
mis-prices a forgone figure — it rewrites what you actually earned.

**Schema delta**: `ledger` deleted; `goal.achieved_on` and `item.completed_on`
added (13 D7's *"status is the one thing that mutates rather than appends"* left
both earn sources undateable); `xp_high_water` added.
