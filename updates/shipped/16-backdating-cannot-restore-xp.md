# 16 — Backdating restores the streak but not the XP

Status: shipped
Type: wayfinder:grilling
Assignee: msinghbehl (agent session)
Blocked by: [15 — Versioning the counterfactual](./15-versioning-the-counterfactual.md) — ✅ shipped 2026-08-30, so this ticket is unblocked and narrowed

Found by [14 — What "stake" means when ranking the Check-in's three questions](./14-checkin-stake-ranking.md)
(D2, and the finding at its end). ⚠️ **This is a correctness gap in shipped
[09](./09-progression-xp-levels.md), not a new feature** — sibling
to [15](./15-versioning-the-counterfactual.md).

## Question

**When a backdated Completion or Entry changes a closed period's outcome,
what happens to the XP that was already awarded — or already lost — for that
period?**

## The gap

Three shipped decisions are individually right and jointly inconsistent:

- **XP is awarded at period close.** [09](./09-progression-xp-levels.md)
  is explicit about why: *"Award at close, or the ledger can record a loss
  for a period that a shield then absorbs."*
- **Ledger rows are never voidable** (03 D7). Items, Goals, Habits,
  Allowances and Entries all soft-delete; the Ledger is economy truth. The
  inherited note said: *"A 'correction' is a new compensating row, **if this
  ticket decides corrections exist at all**."* ⚠️ **09 never decided they
  do** — no decision in 09 D1–D14 mentions compensating rows.
- **Backdating is free and unbounded.**
  [04](./04-telegram-bot-evolution.md): *"a late Completion or Entry
  simply changes what the next fold returns. No streak repair, no
  recalculation job, no reopening a closed period."*

So on Tuesday morning you say *"went to the gym yesterday"*:

```
STREAK  (folded)     Monday re-folds `met`   → 47-day streak restored ✅
LEDGER  (immutable)  Monday's break loss stays booked                ❌
                     Monday's earn was never written                 ❌
```

**The two permanently disagree about the same night**, and
[LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md) guarantees the
disagreement is visible: the streak widget says 47, the XP window says you
lost 25% of it.

The same runs in reverse for the Cap backfill that 14 D1 introduced: logging
yesterday's forgotten calories can turn a `met` period into a breach, but the
`met` award is already banked.

## Why it is not obviously fixable

Every cheap answer breaks something shipped:

- **Void the row** — breaks 03 D7's immutability, which is the property that
  makes the Ledger economy truth.
- **Write a compensating row** — the obvious candidate, and 03 D7 pre-approved
  the shape. But it needs an author: LVTM-0006 keeps the nightly job a *pure
  notifier* that mutates nothing, so the write must ride the backdated
  capture itself. Also needs a rule for what it does to
  [LVTM-0012](../../docs/adr/0012-xp-is-windowed-growth-from-a-baseline.md)'s
  **Level**, which folds positive deltas only and must never fall.
- **Fold XP from the log instead of banking it** — reverses 01 D13's
  *"you never wake up three levels lower because a rule changed"*, and
  re-opens everything [15](./15-versioning-the-counterfactual.md) is about.
- **Accept the divergence** — arguably defensible (the streak is domain truth,
  XP is a windowed motivator), but it should be a **decision**, not an
  omission, and CONTEXT.md currently implies otherwise.

## Open sub-questions

- Does a compensating row carry the **as-of-the-date** rate of the period it
  repairs, or today's? LVTM-0013 says as-of-the-date for forgone; a repair is
  a third case neither rule covers.
- What about **milestones**? A restored 47-day streak may cross a shield or
  milestone boundary that was never awarded.
- What about **Best**? It is the one stored derived value (LVTM-0006's single
  exception) — does a backfill that beats it update it?
- Is there a **staleness bound** on repair even though there is none on
  backdating? 14 D7 deliberately refused a tuned threshold for *asking*;
  whether *paying* needs one is a separate question.

## Constraints inherited

- **The Ledger is immutable** (03 D7) — a repair is an append, never an edit.
- **The Level can never fall** ([LVTM-0012](../../docs/adr/0012-xp-is-windowed-growth-from-a-baseline.md)).
- **The nightly job mutates nothing** ([LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md)).
- **`AUTOINCREMENT` always**; soft-delete never applies to Ledger rows.

## Relationship to 14 and 15

- **14 is unblocked by this** and does not wait on it.
  [LVTM-0023](../../docs/adr/0023-stake-is-a-tier-not-a-magnitude.md) ranks by
  what the *streak* stands to lose — the quantity backdating **can** still
  recover — precisely because the XP quantity cannot be trusted here.
- **15 is the same shape one table over**: a column that prices history is
  wrong when history is re-read. 15 is about mutable *configuration*; this is
  about immutable *records* that outlive the fact they recorded. They may
  want to resolve together.

---

## Settled since this ticket was written — [15 — Versioning the counterfactual](./15-versioning-the-counterfactual.md)

⚠️ **This ticket is materially narrowed.** 15 resolved on 2026-08-30 and
answered the question this ticket's last section left open — *"they may want
to resolve together."* They do not: **15 states the boundary, 16 prices it.**

### What 15 supplies

[LVTM-0025](../../docs/adr/0025-a-correction-differs-a-backfill-completes.md)
closes the set of history-moving acts at **two**, and both are explicit user
writes:

```
CORRECTION   "it was never 2400, I typed it wrong"
             -> the version in force is edited in place
             -> the record was never real

BACKFILL     "I went to the gym Monday, logging it Tuesday"
             -> a Completion / Entry appended with a past date
             -> the record WAS real, the log was incomplete
```

Before 15, *"what moves history"* was an open set — any config edit, any
pause, any due-date change, any backdate. It is now closed, because an
ordinary retune appends a version and **never touches a closed period at
all**
([LVTM-0024](../../docs/adr/0024-anything-the-closed-period-fold-reads-is-versioned.md)).

This is precisely what this ticket said the compensating-row option lacked:
*"it needs an author… the write must ride the backdated capture itself."*
**There are now exactly two candidate authors, both of them user writes.**

### What this ticket must now decide

Two priced cases, not an open question:

| Act | Claim | Streak | `best_streak` | **XP — this ticket** |
|---|---|---|---|---|
| **Correction** | the past was *different* | re-folds | may **fall** (15 D8) | ? |
| **Backfill** | the past was *incomplete* | re-folds | **held** (15 D8) | ? |

The four open sub-questions above are unchanged and still belong here: the
compensating row's rate (as-of-the-date or today's), a restored streak
crossing an unawarded milestone or shield, LVTM-0012's **Level** never
falling, and whether repair needs a staleness bound.

### ⚠️ One listed option is now struck

**"Fold XP from the log instead of banking it"** is no longer available. It
reverses 01 D13 and reopens everything 15 settled — the whole point of
versioning the inputs is that the fold stays pure *and* the Ledger stays
baked. Three options remain: void the row (still breaks 03 D7), write a
compensating row (now has an author), or accept the divergence (still
defensible, but now as a decision rather than an omission).

### One constraint 15 adds

15 D8 established the asymmetry this ticket should probably mirror: **a
backfill must never lower anything.** 14 D1's Cap backfill can turn a `met`
period into a breach, and 09 D8 already refused to price overshoot because
*"scaling the hit by overshoot taxes accurate logging."* If a backfill can cost
XP, late logging becomes expensive and the logs stop being honest — which
degrades every fold in the system, not just this one.

---

# Resolution — 2026-08-30

**The ticket dissolved rather than resolved.** It asked what a compensating
Ledger row should cost. The answer is that there is nothing to compensate,
because **the Ledger's bakedness had already been dismantled by the two
tickets that preceded this one** — and nobody had noticed.

Two ADRs:
[LVTM-0026](../../docs/adr/0026-the-economy-is-a-fold-not-a-ledger.md) (the
economy is a fold, not a ledger) and
[LVTM-0027](../../docs/adr/0027-high-water-marks-are-stored-folds-are-not.md)
(high-water marks are stored; folds are not).

**Net schema: −1 table, +2 date columns, +1 scalar.** The first ticket on this
map to *delete* a table.

---

## D1 — The struck option was the answer, and the strike was wrong

This ticket listed four options and struck *"fold XP from the log instead of
banking it"* on the grounds that it *"reverses 01 D13 and reopens everything 15
settled."* **It does neither.**

01 D13 bakes the delta so *"you never wake up three levels lower because a rule
changed."* That fear was real when written and is now answered by different
machinery: [09 D6](./09-progression-xp-levels.md) built `xp_rates` and
`entity_weights` as versioned tables looked up **as of the period's own date**,
and [LVTM-0024](../../docs/adr/0024-anything-the-closed-period-fold-reads-is-versioned.md)
widened that to every field the fold reads. **Retuning already cannot re-price
last March — `effective_from` does that, not the baked row.**

So the baked delta stopped protecting anything and kept only its cost: a
**frozen number about a fact that can still move**. That is the entirety of
this ticket's bug, and 09 D6 had already written the sentence that dissolves
it — *"the table exists solely to price the counterfactual, which is the one
number that cannot have been baked in."* ⚠️ **That sentence is now wrong in the
useful direction.**

Three facts in shipped work argued the same way, none of them this ticket's
question:

**1. The earn at period close had no author.** 09 says *"award at close."*
[03 D8](./03-backend-data-architecture.md) says *"the nightly job
mutates nothing."* [14 D1](./14-checkin-stake-ranking.md) found where
they collide — an **unlogged Cap day closes `met` and earns XP with no user
write anywhere.** Under a baked Ledger that row had nobody permitted to write
it. This was a live hole in shipped 09, not in 16, and under a fold it stops
existing rather than being adjudicated.

**2. A stamped Area cannot survive a merge.** See D5.

**3. `CONTEXT.md` stated the bug as a virtue.** Its `Completion` entry read
*"domain truth, kept separately from what it was worth in XP."* That separation
**is** the disagreement.

Every other derived thing in this repo already went this way — `period_outcomes`
(03 D8), `current_value` (13), the heatmap
([LVTM-0022](../../docs/adr/0022-the-heatmap-is-the-economy-drawn.md)). The
economy was the last hold-out.

**Three of the four open sub-questions dissolve on contact**, unanswered rather
than answered:

| Sub-question | Why it is gone |
|---|---|
| Repair at as-of-the-date rates or today's? | The fold reads as-of-the-date **by construction**. There is no third case. |
| A restored streak crossing an unawarded milestone or shield? | `milestone_share` folds from the streak, and 03 D8 already folds shields against the 10/25/50/100 thresholds. Both restore themselves. |
| Does a backfill that beats **Best** update it? | `max(stored, fold)` — LVTM-0025 plus D3, no new rule. |

The fourth — a **staleness bound** — dissolves too, and LVTM-0025 set the test
for it: *"do not add one without an argument against a stated number."* Under a
fold there is no repair write to bound; a bound would have to land on
backdating itself, which 04 made free and 14 D7 refused to threshold, and
[LVTM-0016](../../docs/adr/0016-the-new-system-starts-empty.md) bounds it
structurally at day one. **No argument against a number was found, so no
number.**

---

## D2 — `ledger` is deleted; two mutating statuses gain a date

Every earn and loss source in 09's rate table was checked against what the logs
actually hold:

```
habit_completion      Completions x versioned schedule x xp_rates    OK
allowance_period_met  Entries     x versioned bound    x xp_rates    OK
milestone_share       the streak fold x the XP fold of that streak   OK
streak_break_share    same                                          OK
goal_achieved         Goal status -- MUTATES, carries no date        GAP
task_completed        Item status -- MUTATES, carries no date        GAP
```

13 D7 named this exactly: *"status is the one thing here that mutates rather
than appends."* A Habit has a `Completion` row per date; a Goal and a Task flip
a field and **no shipped ticket says when**. That is the same hole LVTM-0016
found in Task_IQ — `set_status` writes `Status` alone — which cost this project
its entire history.

**`Goal.achieved_on` and `Item.completed_on`, as plain date columns.** Not
`Completion`-style rows: 15 refused the column form for **Pause** because *"a
second holiday would erase the first"*, and that argument needs the event to
**recur**. A Task completes once; a Goal is achieved once. The condition 15
stated is met, so the cheap form is the correct one.

⚠️ **LVTM-0024's test governs the denominator, not the numerator.** `required`
is configuration and gets versioned; `satisfied` is the log. A literal reading
of *"a field is versioned iff `mark(day)` reads it"* would version
`completed_on`, which is wrong — it is an event record, not a commitment.
Banked in LVTM-0026 because the next engineer will hit it.

---

## D3 — The Level had to be protected, by a rule that already existed

LVTM-0012 says the Level *"can never fall."* That was free while the Ledger was
append-only — a positive row could never leave. **As a fold it is false:** 14
D1's Cap backfill revokes a fake `met`, the `+10` leaves `Σ Δ>0`, and the Level
ticks down **because you honestly logged yesterday's dinner.** That is 09 D8's
honest-logging tax on a *fourth* gauge, after overshoot, body weight (13 D5)
and `best_streak` (15 D8).

The rule for moving the stored peak did not have to be invented — 15 D8 already
wrote it for `best_streak`, and it applies unchanged:

```
normal advance   ->  max(stored, fold)
BACKFILL         ->  max(stored, fold)     -- held, never lowered
CORRECTION       ->  fold                  -- re-folded, may FALL
```

So LVTM-0006's *"single stored value"* becomes a **class**, described more
precisely rather than widened: **high-water marks are stored, folds are not** —
`best_streak` (Habit), `best_streak` (Allowance), `xp_high_water` (global).
A peak is not derived from live history; it is derived from history *as it was
believed at the time*, which is the one thing a fold over the current log cannot
recover. That is why exactly these three resist LVTM-0006 and nothing else does.

**The XP, not the integer level.** LVTM-0012 keeps `A` tunable *"only because
the Level is presentation over a fold"*; storing the level would freeze that
out and lose the distance travelled inside the current level.

Every branch has an author — the ordinary advance rides the Completion or
Entry, the two repair branches ride the Correction or Backfill. **03 D8's pure
notifier is untouched.**

---

## D4 — A backfill costs what a timely log would have cost

14 D1's Cap backfill turns `met` into a breach. Under a fold that revokes the
earn **and** books the break loss:

```
allowance_period_met   -10    the win was never real
streak_break_share    -500    25% of what a 200-day streak banked
                      ----
                      -510    against a 30-day window holding ~1,100
```

15 handed this forward as the thing to fear: *"if a backfill can cost XP, late
logging becomes expensive and the logs stop being honest."* **The objection
misfires, and the reason is precise.**

09 D8 refused a penalty **scaled by a number you report** — *"scaling the hit
by overshoot taxes accurate logging"*, log it smaller and pay less. This
penalty is scaled by nothing you report: the breach is binary (10 D9) and the
loss is a share of what the streak banked. **A backfill costs exactly what
logging on the day would have cost, not a penny more. There is no dial.** It
prices the breach, not the lateness.

Rejected: **revoke the gain, suppress the break loss.** To suppress it the fold
would have to know *how* the break was discovered, which means storing
provenance on every period — the precise stored state D1 deletes. The soft
option costs the whole reframing.

Rejected: **a backfill never lowers live XP.** That re-creates this ticket's own
bug, with the heatmap red and XP green for the same night.

What protects the honest logger is not a softened fold — it is D3's held
high-water marks. **The records survive; the live figures move.** That is what
*"a backfill never lowers anything"* means once you notice it was always a claim
about high-water marks and never about folds.

---

## D5 — Area is inherited live; ⚠️ 02 D10 superseded

Two shipped decisions were in flat contradiction, and deleting the table forced
the choice rather than letting it be inherited:

| | |
|---|---|
| **02 D10** | *"an Area not recorded at write time is gone permanently… the entry records what was true then"* |
| **LVTM-0024** | *"`area` stays mutable, so re-filing re-files history, which is what filing means"* |

**The deciding argument is not principle — it is that stamping produces an
unrenderable screen.** 02 D5 permits Area **merges**, so a stamped row can
point at an Area that no longer exists; `Growth`'s breakdown then either
renders a slice for a deleted Area or drops it and stops summing to 100%. 11
built `AreaShare` with the rival **computed rather than named** for exactly
this reason — *"so it survives 02 D5's renames and merges"* — and the stamped
`area_id` was the one thing on that screen that did not.

The cost is real and accepted: *"where did my effort go last March"* answers
with today's filing. That is correct rather than lossy — you re-filed because
the old filing was wrong, and in LVTM-0025's vocabulary a re-filing is a
**Correction**. Corrections re-fold.

---

## D6 / D7 — The one artifact a fold cannot reach

The monthly **coaching note** (09 D12) is stored *because it cannot be
re-derived*. Backfill March in August and it still quotes the numbers that were
wrong; 14 D3 lists it among what a wrong record corrupts. **This ticket's
divergence survives in exactly one place — the place the fold cannot reach.**

⚠️ **The recommendation here was overridden.** The session argued for leaving it
with its date as its disclaimer — a dated document, not a rendering of a number,
and 09 D12 chose an LLM note *over* an arithmetic remedy for that reason. The
user chose **regenerate**, and the ticket records the override rather than the
recommendation.

How it lands was then constrained by two shipped rules:

- **04 D7 requires the receipt to be immediate with its gauge**, so a
  synchronous LLM call inside the Telegram handler is out. The repair write
  queues the call on the bot's **existing async loop**.
- **03 D8's *"the nightly job mutates nothing"* does not block this** — that
  rule is about derived domain state, and the scheduler already writes
  `notifications_sent` and the monthly note itself.

**The new note appends; it does not replace.** `coaching_note` has no stated
uniqueness, so replacing the body would **erase advice you actually read and
acted on** — and LVTM-0025 spent its entire UI section on that exact
distinction. This is a **supersede**, not a Correction: the note was honest
when written and the month underneath it moved. Latest by `created_at` is
current, the archive shows a version strip like any versioned bound, and
**no schema change is needed**.

---

## D8 — ⚠️ 05 D7's sweep safety is void, and the preview absorbs it

05 D7 justified building the bulk sweep partly on an inherited safety:

> *"Ledger entries stamp their Area at award time and are immutable (02 D10),
> so a sweep rewrites present tagging and **can never rewrite history**."*

D5 removes it. Sweeping 40 items from `Personal` to `Work` now re-attributes
every one of their historical earns, and `AreaShare` on six pages plus
`Growth`'s breakdown all move at once. That is **correct** under D5 — a sweep
is a re-filing, a re-filing is a Correction, Corrections re-fold — but it is a
materially bigger blast radius than 05 signed up for.

The real safety turns out to be the one 05 **built** rather than the one it
inherited: the sweep applies under a batch id and **undoes as a unit**, which
is strictly better than immutability was, because it covers the present tagging
too.

And the preview absorbs the growth: 05 built it grouped by *source* Area
specifically to make the blast radius visible before committing, so it now
shows **the historical XP moving with each group** alongside the item counts.
Same fold `AreaShare` already runs; no new state.

Rejected: **excluding the sweep from history re-filing** (bulk moves tagging,
single-item moves history) — inconsistent, and unimplementable without the
per-period provenance D1 and D4 both delete.

---

## Schema

```sql
-- DELETED
ledger { id, ts, source_type, source_id, event, xp_delta, area_id }

-- ADDED
goal.achieved_on    DATE NULL     -- so goal_achieved is foldable
item.completed_on   DATE NULL     -- so task_completed is foldable
xp_high_water       INTEGER       -- global scalar, LVTM-0027

-- UNCHANGED, now load-bearing for realized XP as well as the counterfactual
xp_rates        { id, event, xp, effective_from }
entity_weights  { id, entity_type, entity_id, weight, effective_from }
coaching_note   { id, period_start, period_end, body, model, created_at }
```

⚠️ **`xp_rates` and `entity_weights` are now load-bearing for realized XP.**
Overwriting a row instead of appending one no longer merely mis-prices a
forgone figure — it rewrites what you actually earned.

---

## What this amends in shipped work

| Where | What changes |
|---|---|
| **01 D13 / 03 D7** | The `ledger` table is **deleted**. Its immutability rule has nothing left to govern. |
| **02 D10** | ⚠️ **Superseded.** The stamped `area_id` goes; Area is inherited live. |
| **05 D7** | ⚠️ Its sweep safety is **void**; the preview gains an XP line (D8). |
| **09 D4** | *"One Ledger, four folds"* → **no Ledger, four folds.** |
| **09 D6** | *"The table exists solely to price the counterfactual"* — `xp_rates` now prices everything. |
| **09 "award at close"** | The author hole **dissolves**. Nothing is written at close, so it no longer contradicts 03 D8. |
| **LVTM-0006** | The carve-out is a **class**, not a single value (LVTM-0027). |
| **LVTM-0012** | Never falls **except on a Correction**. |
| **LVTM-0013** | The earn/forgone mirror becomes **one code path**, branching on `met`. |
| **LVTM-0023** | ⚠️ Its magnitude **loses its stated immunity** to 15. Same answer, different route; stop citing the immunity. |
| **08 D-init** | *"The Ledger must not be backfilled"* becomes **structural** — there is nothing to backfill. |
| **CONTEXT.md** | The **Ledger** entry is **retired**; `Completion`, `Void`, `Sweep`, `Progression`, `Growth`, `Level`, `Forgone`, `Coaching note`, `Stake` and `Backfill` all updated. |

## What was checked and holds unchanged

- **LVTM-0022** — the heatmap is `satisfied ÷ required` and the economy is now
  the same fold *literally* rather than by discipline. Its guarantee that the
  two *"can never disagree"* was the thing this ticket was failing to honour;
  it now holds by construction.
- **LVTM-0014** — losses still price only the destruction of accumulated
  state; the fold changes where the number comes from, not what it means.
- **14's ranking** — `best_streak` is still what a backfill can rescue, and
  the tier order is untouched.
- **Performance** — folding all-time XP walks the same tables the streak fold
  has walked on every read since LVTM-0006, and 03 chose window functions for
  precisely this class of work. Accepted knowingly, as it was there.
