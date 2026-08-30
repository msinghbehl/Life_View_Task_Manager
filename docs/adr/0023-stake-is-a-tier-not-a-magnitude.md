# LVTM-0023 — Stake is a tier, not a magnitude: repair › prevent › exit

> ⚠️ **Amended 2026-08-30 by
> [LVTM-0026](./0026-the-economy-is-a-fold-not-a-ledger.md).** The magnitude was
> chosen partly because it *"sums booked Ledger rows rather than reading
> `xp_rates`, so it is immune to 15."* There are no booked rows any more; it
> reads versioned rates like every other economy figure. **The answer is
> unchanged** — as-of-the-date lookup returns what the row held — but the
> immunity is no longer a reason to prefer this formula and must not be cited
> as one. Everything else in this ADR stands.

Decided 2026-08-29 in
[14 — What "stake" means when ranking the Check-in's three questions](../../updates/shipped/14-checkin-stake-ranking.md)
(D2/D3/D4/D5/D7/D8). Discharges the ranking function
[LVTM-0015](./0015-a-push-is-a-question.md) named but never defined.

**Rank a push's questions by what the answer *does*, never by how bad the
thing is. Magnitude breaks ties inside a tier and decides nothing across
tiers.**

```
tier 1  REPAIR   the answer fixes a record that is wrong right now
tier 2  PREVENT  the answer stops a state change at a known boundary
tier 3  EXIT     the answer leaves a state that is not getting worse

within a tier:  SHARE × Σ xp_delta over the streak window   (LVTM-0014)
```

## Why magnitude alone cannot work

07 D9 capped the Check-in at three questions *"ranked by what stands to lose
the most today"* and never defined the comparison. The obvious reading —
**forgone XP** — is a trap, and it fails three times over:

1. **[LVTM-0014](./0014-structure-punishes-the-economy-rewards.md) gives
   overdue Goals no XP cost at all**, because structure already punishes
   them. Ranked on forgone XP an Overdue Goal scores **zero**, never reaches
   the top three, and is buried forever. The one question 01 designed to
   *demand* an answer becomes the one you are never asked.
2. **A Review has no XP either.** `Stalled` is a status, not a Ledger event.
3. **A backfill's XP is already spent.** XP is awarded at period close into
   an immutable Ledger; by the time the Check-in asks, the break loss is
   booked and nothing can un-book it.

Three of the three candidates are mispriced. That is not a metric needing a
correction term — it is the wrong axis.

The tempting repair is a **re-float**: forgone XP plus a term that lifts the
structurally-punished cases back into contention. 14 refused it as the fudge
factor its own ticket warned against. Tiering reaches the same outcome from a
principle, and a principle can be applied to candidate four.

## The three candidates are not commensurable, and that is the finding

| | The answer… | Cost of one more day of silence |
|---|---|---|
| **Backfill** | **repairs** a record that is wrong right now | Every fold reading it stays wrong — streak, Best, heatmap, Level, coaching note |
| **Review** | **prevents** a state change (2nd miss → `Stalled`) | A cliff arrives |
| **Overdue Goal** | **exits** a state | Nothing. `slip_count` does not tick; day 40 ≡ day 4 |

They differ in **kind**, not degree. Any single scalar has to invent an
exchange rate between "the system is lying about last Monday" and "a decision
is unmade" — which is 10 D11's rejected move (*"inventing an exchange rate
makes the headline number lie"*) in a different frame.

## Every rank came from a decision already shipped

Nothing here was invented. Each tier is another ADR pointed at a new surface:

- **Repair first** — [LVTM-0006](./0006-nothing-derived-is-stored.md) stores
  nothing derived, so a wrong log is a wrong *everything*. This is
  [12 D4](../../updates/shipped/12-dashboard-and-heatmap.md)'s argument for
  admitting Unclassified to the alert zone — *"a held Entry means every gauge
  on this very page is under-counting"* — reused unchanged one surface over.
- **Prevent second** — 10 D9 verbatim: *the only moment a nudge can still
  change the outcome.*
- **Exit last** — nothing decays, and
  [12 D5](../../updates/shipped/12-dashboard-and-heatmap.md)'s uncapped alert
  zone already holds it until it is resolved, extended or abandoned.

## ⚠️ The obvious tier is backwards, because backdating is free

14's own ticket proposed `can-still-act-today` first, on the reading that a
backfill *"changes the record, not the outcome"*.

That is false here. **04 settled that backdating needs no mechanism**: a late
Completion *"simply changes what the next fold returns. No streak repair, no
recalculation job, no reopening a closed period."* Answering *"did you go to
the gym yesterday?"* on Tuesday morning retroactively makes Monday `met` and
a 47-day streak survives.

So the backfill is the **only** question that can undo a loss that has
already happened — and the proposed tier would have sorted it last. The
lesson generalises: **in a system that stores nothing derived, the past is
still editable, so "can still act" is not a tier — it is a constant.**

## A Shield zeroes stake, mechanically

Shields are `auto-spent` at close and, like streaks, **folded not stored** —
so by the time the Check-in asks, a shielded miss is already absorbed and the
streak already reads held. LVTM-0014 is explicit: *"Shield spent → streak held
→ nothing destroyed → loss 0."*

**Therefore a 47-day streak with two shields ranks below a four-day streak
with none**, and no rule had to say so. That reads wrong for a second and is
right on inspection: making the miss not matter is the shield's entire
purpose, and a long streak with **no shields left** is the most exposed thing
in the system. The formula says it without being told.

Rejected: pricing the spent shield so it does not zero out. It needs a shield
price no ADR has, invented inside a decision whose job is to rank rather than
to price.

## Starvation is bounded by the dedupe key that already exists

Repair-first has one failure mode: a week away accumulates seven un-repaired
periods, all tier 1, and the Overdue Goal is never asked again.

`notifications_sent`, keyed `(kind, entity, period_start)`, fixes it with no
new mechanism — LVTM-0015 already noted that pointing a repeating fact at it
means the fact *"structurally cannot repeat within its period."*

| Question | `period_start` | Effect |
|---|---|---|
| Backfill | the closed period | Asked **once, ever**; the tier drains itself |
| Review | the review period | Once per review cycle |
| Overdue Goal | its **`target_date`** | Once on going overdue — reappears **only if Extended** |

The last row is the sharp one: **an extension is what re-earns the question.**
07 D9's *"fades on its own, with no decay rule written for it"* stops being a
hope and becomes the key's arithmetic.

**Exclusion is deferral, not deletion** — only *sent* questions are logged, so
a question that lost the rank-3 cut competes again tomorrow.

Rejected: a hard backfill window (ignore periods older than N days). It bounds
the burst as well as the repeat, but N is a tuned threshold, which LVTM-0015
and 12 D4 both refuse. The dedupe governs **asking**; backdating itself stays
unbounded.

## What this buys

- **The push and the page never disagree.** The exit tier reuses
  [12 D6](../../updates/shipped/12-dashboard-and-heatmap.md) verbatim —
  `slips_exhausted DESC, days_overdue DESC` — so the Check-in and `Today` name
  the same worst Goal. 12 D6 declined to defer to 14 on the grounds that
  *ranking-to-exclude is load-bearing while ranking-to-order is a nicety*;
  asked whether the two **agree**, they do, and 12 D6's stated reason (*"out
  of road before old, which matches what you can still do about each"*) was
  already an answerability argument.
- **One function serves both pushes.** Every **Last Call** candidate is tier 2
  by construction, so the tier term is constant and the function collapses to
  pure magnitude. No second ranking exists to drift.
- **Immunity to [15](../../updates/shipped/15-versioning-the-counterfactual.md).**
  The magnitude sums booked **Ledger rows**, not `xp_rates` — alone among
  economy reads, it needs no as-of-the-date lookup and cannot be rewritten by
  retuning a Cap.
- **Stability without a stability rule.** The rule never moves; the list
  changes only when your situation does, and the dedupe key stops anything
  re-competing.
- **No new stored column.** Tier from type, magnitude from the Ledger, dedupe
  from an existing append-only log. LVTM-0006 holds.

## What this costs

- **A shielded long streak is asked late or not at all.** Correct by the
  argument above, but it will look like a bug the first time a 47-day streak
  loses a slot to a four-day one. It is this ADR.
- **An Overdue Goal is asked roughly once.** Accepted, and only safe because
  12 D5 made the `Today` pin **uncapped** — if that ever caps, this tier
  ordering must be revisited, because the two are load-bearing for each other.
- **The tiers are a fixed list of three.** A fourth candidate type has to
  argue which tier it enters, which is the intended cost — the same shape
  LVTM-0015 imposed on a fourth push kind.

## For the next engineer

- **Before ranking any new question, ask what the answer *does* — not how bad
  the thing is.** Importance decides what is worth showing; LVTM-0015 already
  made answerability decide what is worth interrupting for. This ADR is that
  same move one level down, inside the interruption.
- **Never add a re-float term to lift a low-scoring candidate.** If a
  candidate scores zero on your magnitude, it is in the wrong tier or the
  magnitude is the wrong axis. That is what forgone XP was.
- **Never rank a push by forgone XP.** Three of the three candidates are
  mispriced by it, each for a different reason.
- **A Shield lowering stake to zero is not an oversight.** It is LVTM-0014
  read correctly.
- **`notifications_sent` is the rate limiter, always.** Do not add a decay
  curve, an age cutoff or a count threshold — pick the right `period_start`
  and the repeat becomes structurally impossible.
