# LVTM-0026 — The economy is a fold, not a ledger

Decided 2026-08-30 in
[16 — Backdating restores the streak but not the XP](../../updates/shipped/16-backdating-cannot-restore-xp.md)
(D1/D2/D4/D5). ⚠️ **Supersedes [02 D10](../../updates/shipped/02-categorization-life-domain-taxonomy.md)**
(the stamped `area_id`), **deletes the `ledger` table** introduced by 01 D13,
and completes the family begun by
[LVTM-0006](./0006-nothing-derived-is-stored.md).

**There is no Ledger. XP is folded from the domain logs on every read, at
as-of-the-date rates, exactly like the streak, the heatmap and `Remaining`.
The streak and the XP window therefore cannot disagree about the same night.**

```
-- deleted
ledger { id, ts, source_type, source_id, event, xp_delta, area_id }

-- added, so the two mutating statuses become foldable
goal.achieved_on   DATE NULL
item.completed_on  DATE NULL

earned(a,b)  = Σ over periods met in [a,b]      of rate(event, period_start)
                                                 × weight(entity, period_start)
forgone(a,b) = Σ over periods due-and-not-met   of the same two lookups
area(earn)   = the source entity's area, read live
```

## The bakedness was defending against a threat that no longer exists

01 D13 baked the delta in at award time for a stated reason: *"you never wake
up three levels lower because a rule changed."* That was correct when it was
written, and it is the whole reason a `ledger` table existed at all — a rate
in force last March was otherwise unrecoverable.

It is no longer the only way to recover it, and has not been since
[09 D6](../../updates/shipped/09-progression-xp-levels.md) built `xp_rates`
and `entity_weights` as versioned tables looked up **as of the period's own
date**, and [LVTM-0024](./0024-anything-the-closed-period-fold-reads-is-versioned.md)
widened that to every field the fold reads. Retuning a rate today already
cannot re-price last March; `effective_from` does that job, not the baked
delta.

So the baked row stopped protecting anything and kept only its cost: it is a
**frozen number about a fact that can still move**. That is the whole of
16's bug, and 09 D6 had already written the sentence that dissolves it —
*"the table exists solely to price the counterfactual, which is the one number
that cannot have been baked in."* ⚠️ **That sentence is now wrong in the
useful direction:** `xp_rates` prices everything, and realized XP is priced
the same way as the counterfactual it mirrors. 09 D4's *"one Ledger, four
folds"* becomes **no Ledger, four folds**, and
[LVTM-0013](./0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md)'s
*"the earn and forgone views are mirror images"* stops being a design
principle and becomes one code path with a `met` / `not met` branch.

## Three things this repairs that were not 16's question

**1. The earn at period close had no author.** 09 says *"award at close"*;
[03 D8](../../updates/shipped/03-backend-data-architecture.md) says *"the
nightly job mutates nothing"*; and 14 D1 found the case where they collide —
an **unlogged Cap day closes `met` and earns XP with no user write anywhere**.
Under a baked Ledger that row had nobody permitted to write it. Under a fold
nothing needs writing at close, and the contradiction stops existing rather
than being adjudicated.

**2. Area could not survive a merge.** 02 D10 stamped `area_id` *"at award
time"* and called it *"the one place an Area is duplicated rather than
inherited."* But 02 D5 permits Area **merges**, so a stamped row can point at
an Area that no longer exists — and `Growth`'s breakdown then either renders a
slice for a deleted Area or drops it and stops summing to 100%. 11 built
`AreaShare` with the rival **computed rather than named** precisely *"so it
survives 02 D5's renames and merges"*; the stamped id was the one thing on
that screen that did not. Area is now **inherited live**, which is also what
LVTM-0024 requires: *"re-filing re-files history, which is what filing means."*
In [LVTM-0025](./0025-a-correction-differs-a-backfill-completes.md)'s
vocabulary a re-filing is a **Correction**, and Corrections re-fold.

**3. `CONTEXT.md` stated the bug as a virtue.** Its `Completion` entry read
*"This is domain truth, kept separately from what it was worth in XP."* That
separation is the disagreement 16 exists to close.

## A backfill costs what a timely log would have cost

14 D1's Cap backfill turns a `met` period into a breach. Under a fold that
revokes the `allowance_period_met` earn **and** books the
`streak_break_share` loss — on a 200-day daily Cap, roughly `−510` against a
window that normally holds `~1,100`.

That looks like the failure refused three times already — 09 D8's overshoot,
13 D5's body-weight streak, 15 D8's `best_streak` — and it is not, for a
reason worth stating precisely:

> **09 D8 refused a penalty scaled by a number you report.** *"Scaling the hit
> by overshoot taxes accurate logging"* — log it smaller, pay less. This
> penalty is scaled by nothing you report: the breach is binary (10 D9) and
> the loss is a share of what the streak banked. **A backfill costs exactly
> what logging on the day would have cost, not a penny more.** There is no
> dial. It prices the breach, not the lateness.

The middle option — revoke the unearned gain but suppress the break loss —
does not survive contact with LVTM-0006. To suppress it, the fold would have
to know *how* the break was discovered, which means storing provenance on
every period: the exact stored state this ADR deletes.

What protects the honest logger is not a softened fold. It is
[LVTM-0027](./0027-high-water-marks-are-stored-folds-are-not.md)'s pair of
held high-water marks. **The records survive; the live figures move.** That
is what *"a backfill never lowers anything"* means once you notice it was
always a claim about high-water marks and never about folds.

## The one artifact a fold cannot reach

The monthly **coaching note** (09 D12) is stored *because it cannot be
re-derived* — LVTM-0006's converse. Backfill March in August and the note
still quotes the numbers that were wrong, and 14 D3 lists it among what a
wrong record corrupts.

**It regenerates.** The repair write queues the call on the bot's existing
async loop, so 04 D7's receipt still lands immediately with its gauge, and the
new note **appends** for the same period rather than replacing the body —
latest-by-`created_at` is current, and the advice you actually read and acted
on stays readable. No schema change. This is a **supersede**, not a
Correction: the note was honest when written, and the month underneath it
moved.

## For the next engineer

- **Never reintroduce a stored XP row**, not as a cache and not as an audit
  trail. It will look like an optimisation the first time an all-time fold
  feels slow. The streak fold has walked all of history on every read since
  LVTM-0006 and that cost was accepted knowingly; XP is the same class of
  work over the same tables, and 03 chose window functions for exactly this.
- **`xp_rates` and `entity_weights` are now load-bearing for realized XP**,
  not just for the counterfactual. Overwriting a row instead of appending
  one no longer merely mis-prices a forgone figure — it rewrites what you
  actually earned. LVTM-0024's rule tightens rather than relaxes.
- ⚠️ **LVTM-0024's test governs the denominator, not the numerator.**
  `required` is configuration and gets versioned; `satisfied` is the log.
  `Goal.achieved_on` and `Item.completed_on` are **event records**, not
  versioned config, and a literal reading of the test would wrongly version
  them. They are safe as plain columns for 15's own stated reason — the
  column form was refused for **Pause** because *"a second holiday would
  erase the first"*, and that argument needs the event to **recur**. A Task
  completes once; a Goal is achieved once.
- **[LVTM-0023](./0023-stake-is-a-tier-not-a-magnitude.md)'s magnitude loses
  its stated immunity to 15.** It was chosen partly because it *"sums booked
  Ledger rows rather than reading `xp_rates`"*. With no booked rows it reads
  versioned rates like every other economy figure. The **answer is
  unchanged** — as-of-the-date lookup returns what the row held — but the
  property is no longer a reason to prefer that formula, and should not be
  cited as one.
- **05 D7's sweep safety is void.** It read *"Ledger entries stamp their Area
  at award time and are immutable (02 D10), so a sweep rewrites present
  tagging and can never rewrite history."* A sweep now re-attributes the
  historical XP of every item it touches. The real safety is the one 05
  actually built — the batch id that undoes as a unit — and the grouped
  preview now shows the XP moving with each group, because the blast radius
  grew and the preview exists to make it visible.
- **08's *"the Ledger starts empty and must not be backfilled"* becomes
  structural.** There is nothing to backfill. Under
  [LVTM-0016](./0016-the-new-system-starts-empty.md) the logs start empty and
  the economy starts empty with them, by construction rather than by
  discipline.
