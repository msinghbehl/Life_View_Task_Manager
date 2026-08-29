# 13 — Measured Goals: levels vs. sums, and the reading log

Status: shipped
Assignee: msinghbehl
Type: wayfinder:grilling

Blocked by: [03-backend-data-architecture](./03-backend-data-architecture.md) ✅

## Question

Does a Goal with a numeric measure get its own **append-only log of
readings**, rather than a single overwritten `current_value`?

## Why this surfaced

A weight tracker — "lose 20 lbs in 2 months, about 2.5 lbs a week" —
does not fit anything already modelled, and the reason is sharper than it
first appears.

**Ticket 10 built Entries to add up.** `Remaining = bound − Σ Entries` is
correct for dollars, calories and minutes: each Entry is a *transaction*,
and the total is their sum.

**Weight is not a sum, it is a level.** You weigh 200, then 197.5, then
195 — each reading **replaces** the last. Summing weigh-ins produces
nonsense. Progress is `(start − latest) ÷ (start − target)`.

So levels and sums were already two different mechanisms in this system,
and nobody had noticed, because no example until now needed a level.
Ticket 01 gave Goals a `current_value`, which *is* a level — so the
mechanism exists, it has just never been examined.

## What this ticket owns

- **Is one `current_value` enough, or does a measured Goal need a log?**
  The user wants a weight *chart*, not a single number — and a chart needs
  history. But a log on a Goal starts to look like an Entry log, and the
  two must not quietly converge (that is exactly the merge
  [LVTM-0004](../../docs/adr/0004-period-outcomes-not-a-merged-entity.md)
  refused for Habit and Allowance).
- **Where does "2.5 lbs a week" live?** Three candidates, and they are not
  equivalent: a derived *pace* toward the Dated Goal (like an Allowance's
  `Pace`, informational only); a real **Floor Allowance** with its own
  streak; or nothing at all, just a number the countdown implies. Note
  that reading a level and logging a weekly delta would **double-count** if
  both existed.
- **Does a level measure ever earn a streak?** "Weighed in this week" is a
  Habit; "lost 2.5 lbs this week" is an outcome you do not fully control.
  Ticket 10's shield/streak machinery assumes the period outcome is a
  consequence of your own logging, which may not hold here.
- **Absorbs an existing map question:** whether Goal `current_value` is
  ever updated automatically or is always entered by hand.

## Already fixed by [03 — Backend & data architecture](../shipped/03-backend-data-architecture.md)

- **Amount-plus-unit is one shared value type** (03 D4), used by Allowance
  bounds, Entry amounts *and* Goal target/current values. Whatever this
  ticket decides, the storage is precision-safe already.
- **`POUNDS` is in the Unit enum** at 1 dp. Fractional readings like
  `197.5` are stored as `1975` tenths — fractions work, floats never.
- **Nothing derived is stored** (03 D8). If a reading log is introduced,
  progress percentage is folded from it on read, never cached.
- **Rows are never hard-deleted** (03 D7); a mis-typed reading would be
  voided via `deleted_at`, as Entries are.

## Settled since this ticket was written — [04 — Telegram bot evolution](../shipped/04-telegram-bot-evolution.md)

**The capture shape is fixed and deliberately fold-agnostic — the fold is
still entirely this ticket's.**

- The Telegram bot emits a **`GoalProgress` operation** carrying
  `amount + unit + target Goal` (04 D11). "read 40 pages" and "weighed 182"
  both produce one. The bot never decides whether that log **sums** or
  **replaces** — that is a property of the Goal, and this ticket's call.
- This was free rather than a concession: `CONTEXT.md` already makes
  amount-plus-unit **one shared value type** across Allowance bounds, Entry
  amounts and Goal target/current values, so the bot's extraction job is
  identical whichever it points at — parse a decimal, resolve a unit, scale
  to an integer per
  [LVTM-0007](../../docs/adr/0007-amounts-are-scaled-integers.md).
- **Deferring capture until this ticket resolved was considered and
  rejected**, on the grounds that the likeliest first measured Goal is a
  reading log and you finish a chapter in bed, not at a laptop.
- **Whatever this ticket decides, the bot's operation does not change.**
  If the answer is a reading log with a `latest`-style fold, it folds; if
  readings sum, they sum. Check that assumption holds against whatever you
  land on — if it does not, 04 D11 needs revisiting rather than quietly
  bending.
- **Backdating is free** (via
  [LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md)): "weighed
  182 on Tuesday" needs no repair path, because nothing derived is stored
  and the next fold simply reads differently.

## Settled since this ticket was written — [05 — View grammar & widget kit](../shipped/05-view-grammar-and-widget-kit.md)

05 fixed the widget kit at **seven** components, and none of them plots a
series over time. So if this ticket decides a measured Goal gets an
append-only **reading log**, it also adds the kit's **eighth widget** — a
chart — and 05's rules apply to it unchanged:

- It must be **scope-bound** (05 D3): "every measured Goal in this Area",
  ordered by `pinned` then urgency — not a chart you place and point at
  Goal #4.
- It gets **its own endpoint** (05 D9), so a reading arriving invalidates the
  chart alone.
- It needs a **`reason` for empty** (05 D8): a measured Goal with one reading
  and no trend yet is empty-*and-correct*, and must not read as broken.

That is a real cost to weigh against a single overwritten `current_value`,
which needs **no new widget at all** — `GoalProgress` already renders it.
The chart is the strongest argument *for* the log and the largest piece of
work it drags in; price them together.

---

## Resolution — 2026-08-29

**A measured Goal folds a log; it never stores where it has got to.** The
ticket asked whether a numeric Goal needs an append-only log of readings,
and priced that against the chart widget it drags in. The answer arrived
from a cheaper direction entirely: `current_value` is **the one column in
this schema where writing a new fact destroys the old one**. Everywhere
else — Entries, Completions, the Ledger — a new fact is appended and its
predecessor survives, voidable but never erased. A weigh-in that overwrites
`200` with `197.5` is a hard delete wearing an `UPDATE`, inside a repo whose
standing rule is that nothing is ever hard-deleted
([LVTM-0002](../../docs/adr/0002-stable-ids-and-soft-delete.md)). Recorded
as [LVTM-0011](../../docs/adr/0011-measured-goals-fold-a-reading-log.md).

That matters for how the decision was *priced*. The ticket framed the chart
as "the strongest argument for the log and the largest piece of work it
drags in — price them together." They came apart: the log is justified by
the append-only rule whether or not a chart ever ships, which made the
chart a separable call rather than a bundled cost. It ships anyway (D6),
but as the log's consequence, not its justification.

The reframing that did the rest of the work: **sum and level are not two
kinds of Goal — they are two folds onto one number.** Ticket 10 built
Entries to add up; body weight replaces instead. That looked like two
progress subsystems, and is not: both fold a log to a `current`, and a
single formula reads progress off it. What actually needed a name was the
*fold*, not the Goal.

And a hole opened on the way in that had nothing to do with logs.
**01 D3's progress formula is simply wrong for a level** —
`current_value / target_value` reports weight 197.5 ÷ 180 as **110%
complete** while you are still 17.5 lbs away. That bug exists today, in a
shipped decision, independent of everything this ticket asked. D2 repairs
it.

---

### D1 — A measured Goal owns an append-only `Reading` log

`current_value` ceases to be a column. A Goal with a numeric measure owns
many **Readings**, each an append-only row, and its current value is folded
from them on read like every other number in the system
([LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md)).

Rejected **keeping the single overwritten value** — the cheapest option,
needing no new entity and no new widget, and the reason it loses is not the
chart. It is that every update is unrecoverable: a mistyped `1820` for
`182.0` cannot be voided, only overwritten again, and the true prior reading
is gone. Every other log in this repo can absorb a typo without losing
history.

Rejected **a log for levels only**, with sums keeping a running total. It
splits measured Goals into two storage shapes to save one table, and D2
then shows the split was never needed — the difference is a fold, not a
schema.

What the log buys beyond the chart, all of it free from existing rules:
**voiding** a bad reading ([LVTM-0002](../../docs/adr/0002-stable-ids-and-soft-delete.md)),
**backdating** with no repair path
([LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md) — the next
fold simply reads differently), and an explainable number: *"you are 12.5%
there because these six readings say so."*

---

### D2 — `measure_kind` and `start_value`: two folds, one progress formula

A measured Goal declares **`measure_kind: sum | level`** and carries a
**`start_value`** alongside `target_value`. Both kinds fold to a `current`,
and one formula reads progress off it:

```
current  =  level → latest live Reading  (or start_value if none)
            sum   → start_value + Σ live Readings

progress =  (current − start_value) / (target_value − start_value)
```

| Goal | kind | start | target | readings | progress |
|---|---|---|---|---|---|
| Lose 20 lbs | `level` | 200 lb | 180 lb | latest 197.5 | 12.5% |
| Raise salary | `level` | 100k | 150k | latest 110k | 20% |
| Finish the book | `sum` | 0 pages | 300 | Σ = 40 | 13.3% |
| Emergency fund | `sum` | $2,000 | $10,000 | Σ = 500 | 6.25% |

The negative denominator is what makes a **descending** Goal work with no
`direction` field at all: `(197.5 − 200) / (180 − 200)` is
`−2.5 / −20`. Down and up fall out of the same arithmetic, which is the
one place this differs from **Allowance**, where `Cap` and `Floor` had to
be declared because a bound is compared rather than interpolated.

`start_value` is also the lever that makes the last row read correctly.
"Save $10k" when you already hold $2,000 is 6.25% after adding $500, not
25% — you are measured against the gap you set out to close, not against
money banked before the Goal existed. Setting `start_value` to `0` instead
expresses the other reading deliberately.

**On the tension with 01 D3**, which explicitly rejected "a declared
measure type (three progress subsystems plus a setup choice every time)":
this is not that. D3 rejected declaring **which rung of the ladder** you are
on — numeric vs. task-share vs. binary — and that ladder survives untouched,
still resolving automatically. `measure_kind` is one boolean *inside* the
numeric rung, asked only when you set a target value, and it selects a fold
rather than a subsystem. The ladder now reads:

```
if target_value:      (current − start_value) / (target_value − start_value)
elif linked Tasks:    done / total
else:                 binary (Active / Achieved)
```

Rejected **inferring the fold from the unit** — no new field, nothing to get
wrong at setup, and wrong on the cases that matter: `USD` is a sum for money
saved and a level for net worth; `COUNT` is a sum for pages read and a level
for a rep max. The unit does not know.

Rejected **making everything a level**, with "read 40 pages" typed as the
running total `140`. It removes the field, and pushes arithmetic onto you at
the exact moment [04](../shipped/04-telegram-bot-evolution.md) optimised
for — texting from bed, having just finished a chapter.

**No new Unit is needed.** `COUNT` carries pages, and the noun comes from
the Goal itself ("40 / 300 pages"). Adding `PAGES` invites `MILES`, `REPS`
and `BOOKS`; `CONTEXT.md` is explicit that a unit carries arithmetic and
display semantics, so each addition is a code change, and `COUNT` has no
semantics to get wrong.

---

### D3 — `Reading` is its own entity, with exactly one Goal

The ticket warned that "a log on a Goal starts to look like an Entry log,
and the two must not quietly converge." Applying
[LVTM-0004](../../docs/adr/0004-period-outcomes-not-a-merged-entity.md)'s own
test — is this a shared *mechanism* or a shared *entity*? — they stay
separate, for one load-bearing reason:

**An Entry is period-scoped; a Reading is goal-lifetime-scoped.** An Entry
drives `Remaining` against a bound inside a day, week or month, and periods
are independent with no rollover. A Reading drives a percentage toward a
target date, and there are no periods at all. Same `{amount, date, note}`
shape, same append-only-and-voidable rules, genuinely different mechanic —
exactly the split that kept Habit and Allowance apart.

**Exactly one Goal per Reading**, unlike Entry→Allowance's many-to-many.
The M2M is safe for Entries because it exists for *containment* — the same
dollar bounded by both `Takeaways` and `Frivolous`. Goals have no
containment, and the meaning of the number depends on the target's
`measure_kind`: one Reading of `500 USD` aimed at both "emergency fund
$10k" (`sum`) and "net worth $100k" (`level`) folds as *+$500* to one and
*a net worth of $500* to the other. The M2M would buy the occasional
convenience of one row serving a book Goal and a yearly-pages Goal, at the
price of a validation rule that both targets share a unit *and* a kind. Not
worth it; log twice.

**A Reading stores no unit — it inherits the Goal's.** An Entry carries one
because it spans several Allowances; a Reading is 1:1, so a second copy
could only ever disagree. Corollary: **changing a measured Goal's unit once
Readings exist is refused**, because every stored amount is a scaled integer
in that unit's smallest increment
([LVTM-0007](../../docs/adr/0007-amounts-are-scaled-integers.md)) and
reinterpreting them silently corrupts the fold.

**The case that looks like a merge and is not:** "$500 into savings" is
genuinely an Entry against a savings Floor *and* progress on a Save-$10k
Goal. Deriving either from the other would contradict 01 D3, which already
ruled that Allowance adherence does **not** feed the Goal percentage. It
does not need to: [04](../shipped/04-telegram-bot-evolution.md) D1 already
returns a **mixed operation list**, so one message emits
`[Entry(…), Reading(…)]` with no new machinery. Separate in the data, fused
at capture — which is where 04 put fusion in the first place.

Rejected the outright **merge** (an Entry that may target Allowances and/or
Goals): one log and one capture path, at the cost of reopening LVTM-0004,
making `Remaining` and goal-progress fold over one table, and contradicting
a shipped attribution rule.

---

### D4 — The required rate is a derived Pace, per week, Dated Goals only

"About 2.5 lbs a week" is **`(target_value − current) ÷ weeks left`**,
folded from the same Readings. Purely informational — never breachable,
never streak-affecting — reusing **Pace**'s existing vocabulary rather than
inventing a second word for the same idea.

Two rules mirror Allowance's Pace exactly. It exists on **Dated** Goals
only, because an Open-ended Goal has no "time left" to divide by — and needs
none, since a **Review** is already its reckoning. And it is expressed **per
week**, because a measured Goal runs in weeks-to-months and "0.36 lbs today"
is noise of precisely the kind that got Pace suppressed on daily Allowances.

It is also more honest than a stored rate. "2.5 a week" was only ever true
on day one; a derived Pace **steepens when you fall behind**, which is the
number that actually tells you something.

Rejected **a real Floor Allowance** — "lose 2.5 lbs/week" as a first-class
Allowance with periods, shields and a streak. Most motivating on paper, and
it fails twice. Either you log the weigh-in as a Reading *and* the weekly
delta as an Entry — the **double-count** the ticket predicted — or you derive
the Entry from consecutive Readings and write it, which is storing derived
state and breaks [LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md)
outright. It also drags in period alignment and a shield pool for a figure
that is one subtraction.

Rejected **nothing at all** — showing percent and days remaining, leaving the
arithmetic in your head. Cheapest, and it drops a number the user reached for
unprompted when first describing the weight tracker.

---

### D5 — Measured Goals never streak; a linked Habit does

Goals carry no periods, no period outcomes, no shields. Wanting a streak on
a measured Goal means creating a **Habit** — "weigh in every Sunday" — and
linking it to the Goal, which needs **zero new machinery**: Habits already
link to Goals many-to-many (01 D4), the streak/shield/pause rules already
work, 01 D3 already says habit adherence does not move the percentage, and
the link already surfaces on the Goal page as *contributing*.

This is LVTM-0004's lesson landing a third time: what looked like it needed
new streak machinery just needed the existing entity pointed at it.

Two reasons to hold the line, beyond the fact that the mechanism is free:

**A shield would forgive physiology.** A Shield absorbs a miss you could
have avoided. Spending one because your body did not cooperate is
incoherent — and it drains a pool that is otherwise protecting something you
actually control.

**It would streak noise, and reward gaming it.** Body weight swings ±2 lbs
on water alone, so a weekly "did you lose 2.5" verdict is substantially
noise — and streaking noise trains you to weigh in at flattering moments,
which corrupts the very log the chart reads from. The ticket's instinct was
right: 10's machinery assumes the period outcome is a consequence of your
own logging, and here it is not.

Rejected **streaking the logging cadence on the Goal itself** ("you have
logged a reading 8 weeks running"). It streaks something controllable, so it
is not incoherent — but it needs a schedule field on the Goal to know when a
reading is due, and that field is a Habit's schedule. It would be a second
Habit implementation wearing a Goal's clothes.

---

### D6 — The kit's eighth widget: `MeasureChart`

[05](../shipped/05-view-grammar-and-widget-kit.md) fixed the kit at seven and
none of them plots a series. It becomes **eight**. All three of 05's rules
are inherited unchanged, and none had to be invented here:

- **Scope-bound** (05 D3): "every measured Goal in this Area", ordered
  `pinned` then urgency — never a chart you place and point at Goal #4.
- **Its own endpoint** (05 D9), so a Reading arriving invalidates the chart
  alone.
- **Its own `reason` for empty** (05 D8).

The empty state turned out smaller than the ticket feared. Because D2 gives
the Goal a `start_value`, and 01 already gives it a `start_date`, the series
**begins with a real datum at `(start_date, start_value)`** — so the *first*
Reading produces a two-point line, not a lonely dot. "One reading and no
trend yet" mostly stops existing; genuine emptiness is only "no readings at
all", which is empty-and-correct on a Goal created this morning.

For a Dated Goal the chart also carries the **D4 Pace line** — where you
would need to be — which is the whole reason a chart beats a number.

Rejected **folding a sparkline into `GoalProgress`**, keeping the kit at
seven with no new endpoint. `GoalProgress` serves *every* Goal, so its
payload would grow for all of them, and 05 D9's stated rationale was that a
Reading should invalidate **the chart alone**. Folded in, one Reading
invalidates the whole Goal list.

Rejected **deferring the chart to 06**. Tempting, because D1 no longer
depends on it — the log accrues history from day one and the chart stays
possible later at no cost. But 05 is shipped and owns the kit, and leaving
it at "seven plus a maybe" makes both
[06](../backlog/06-ui-mockups.md) and [11](../backlog/11-area-views-spec.md)
design against an unknown. Fixing it here is nearly free, since every rule
that defines it is inherited.

---

### D7 — Reaching the target prompts; nothing auto-closes

Crossing 100% fires an **event**: the Goal pins with "mark Achieved?", and
[07](../backlog/07-notifications-motivational-nudges.md) owns the nudge.
Status changes only when you answer. Falling back below target simply
un-fires it, because progress is a fold and nothing was written.

`CONTEXT.md`'s "nothing auto-closes" is scoped to **Overdue**, so it did not
govern this — but extending it is right, and the case is sharpest on levels.
You hit 179.8 on a Tuesday morning after a hard week and you are back to 181
by Friday. Auto-closing a two-month Goal on one flattering reading is worse
than a tap, and *less recoverable* than anything else here: it mutates the
Goal's status rather than appending a fact, so undoing it is a status edit
rather than a void.

The prompt is also the feature. "You hit 180 — mark it Achieved?" is the
celebration; a silent status flip is not. And it hands 07 a concrete,
well-defined event rather than a state change nobody witnesses.

**Progress may exceed 100%** — the bar clamps, the number does not. Losing
25 lbs against a 20 lb target is a fact worth showing.

Rejected **auto-achieving at 100%** (frictionless, unambiguous for sums, and
one water-weight morning closes the Goal) and **auto-achieving sums while
prompting levels** (principled, since a sum is monotonic — but it makes
`measure_kind` govern lifecycle as well as the fold, so two Goals behave
differently at the most emotionally loaded moment in the product).

---

### D8 — 04 D11's mechanism holds; its name does not

The ticket instructed this be checked rather than quietly bent. **The
mechanism survives intact.** The bot emits `amount + unit + target Goal`; a
Reading is `{goal_id, amount, date, note}` — same payload, one target, so
D3's 1:1 rule costs the bot nothing. The bot still never decides whether the
number sums or replaces, because `measure_kind` lives on the Goal, which is
exactly what 04 predicted. Backdating stays free. "Weighed 182" and "read 40
pages" still each produce one operation. **04 D11 does not need revisiting.**

The **name** does, for a reason 04 could not have known. `GoalProgress` is
also one of the widget names in the kit — so one identifier means both a
capture operation and a UI component, and D6 just parked a second chart
component beside it. And 04's operation list reads `Item`, `Entry`,
`Completion`, `GoalProgress`: three entity names and one odd one out, odd
*only because the entity did not exist yet*. Now it does.

The operation is renamed **`GoalProgress` → `Reading`**, across
[04](../shipped/04-telegram-bot-evolution.md) D1/D11, `CONTEXT.md`'s
capture-surface list, and
[LVTM-0009](../../docs/adr/0009-bot-records-events-web-configures.md). A
naming correction only; no mechanism changes, and the `GoalProgress` widget
keeps its name.

---

### Schema additions beyond what 01, 03 and 05 settled

| Addition | From | Why |
|---|---|---|
| `readings` table — `{id, goal_id, amount, date, note?, created_at, deleted_at?}` | D1, D3 | The log. No `unit` column — inherited from the Goal. |
| `start_value` on `goals` | D2 | The baseline progress is measured from. Pairs with the existing `start_date`. |
| `measure_kind` on `goals` — `sum \| level` | D2 | Selects the fold. Null unless `target_value` is set. |
| **Removed:** `current_value` on `goals` | D1 | Now a fold over `readings`. |

`readings` follows the standing rules: `INTEGER PRIMARY KEY AUTOINCREMENT`,
soft-delete via `deleted_at`, read through a `_live` view
([LVTM-0002](../../docs/adr/0002-stable-ids-and-soft-delete.md)).

**Considered and rejected: making `start_value` the first Reading**, which
would be more purely append-only and remove a stored field. A `sum` Goal
starting at zero would need a pointless zero-reading, and no Goal would show
progress until you had logged once. `start_date` is already a stored field
on the Goal (01), so the pair is symmetric — and the baseline is *setup*,
which per [LVTM-0009](../../docs/adr/0009-bot-records-events-web-configures.md)
is the web UI's job, not an event the bot records.

---

### What this ticket absorbed and dissolved

The map carried an open question — **is a Goal's `current_value` ever
updated automatically, or always entered by hand?** It does not resolve; it
**dissolves**. The column is gone (D1), and D3 forbids deriving a Reading
from an Entry against a linked Allowance. There is nothing left to update
automatically, and the hand-entry question becomes the ordinary one every
log already answers: you log a Reading, from Telegram or the web.

---

### Downstream effects on other tickets

- **[06 — UI mockups](../backlog/06-ui-mockups.md)** — the component
  inventory it mocks is now **eight** widgets, not seven. `MeasureChart` is
  the only one plotting a series, so it is the only one whose empty,
  single-point and dense states differ visually rather than just in copy.
  The Pace line (D4) and the clamped-bar-with-uncapped-number rule (D7) are
  both its job to draw.
- **[07 — Notifications](../backlog/07-notifications-motivational-nudges.md)**
  — gains a concrete event to price: **target reached** (D7), which is a
  *win* nudge rather than a warning, and the first of those in the system. It
  also inherits a second Pace to decide about — Goal Pace (D4) joins Allowance
  Pace on the "does falling behind get pushed at you" question.
- **[09 — Progression: XP & levels](../backlog/09-progression-xp-levels.md)**
  — inherits a new question this ticket deliberately did not answer: whether
  logging a Reading earns XP, and whether hitting a measured target is a
  Ledger event. D5's reasoning is a warning it should weigh: rewarding a body
  outcome rewards physiology, while rewarding the *logging* rewards a
  behaviour — and 09 owns which.
- **[11 — The six Area views](../backlog/11-area-views-spec.md)** — Fitness
  now has a candidate answer to 05's sharpened question, *"what does a
  hand-written page do that the generic layout does not?"* A weight chart
  with a Pace line is the most obviously Fitness-shaped thing in the kit. 11
  decides whether that is enough to justify a bespoke page, or whether
  `MeasureChart` in the generic layout already covers it.
- **[12 — Dashboard & heatmap](../backlog/12-dashboard-and-heatmap.md)** —
  one more widget competing for bottom-bar-adjacent space, and one more
  candidate for "how many gauges before the dashboard is wallpaper". `pinned`
  plus urgency ordering (05 D3) is the mechanism it spends.
- **[04 — Telegram bot evolution](../shipped/04-telegram-bot-evolution.md)**
  — shipped, and edited by D8 for the operation rename only. Its mechanism is
  confirmed unchanged.
