# LVTM-0006 — Nothing derived is stored, so the nightly job is a notifier

Decided 2026-08-18 in
[03 — Backend & data architecture](../../updates/shipped/03-backend-data-architecture.md)
(D8). Extends [LVTM-0001](./0001-derive-dont-store-counters.md) to its
logical end.

**No period state is stored.** Period outcomes, streak, shields,
`Remaining`, `Pace` and XP total are all folded from the append-only logs
on every read. `best_streak` remains the single stored value, exactly as
LVTM-0001 carved out, because a schedule change makes it non-recomputable.

⚠️ **Amended 2026-08-30 by
[LVTM-0026](./0026-the-economy-is-a-fold-not-a-ledger.md) and
[LVTM-0027](./0027-high-water-marks-are-stored-folds-are-not.md).** *"XP total"*
understated it — the whole economy is now a fold and the `ledger` table is
**deleted**, so nothing about XP is stored either. And the carve-out is no
longer *"the single stored value"*: it is a **class** — high-water marks are
stored, folds are not — holding `best_streak` per Habit, `best_streak` per
Allowance and the global `xp_high_water`, all three moved by
[LVTM-0025](./0025-a-correction-differs-a-backfill-completes.md)'s three
branches. The rule this ADR states is unchanged; it now has fewer exceptions
to it, described more precisely.

## The design that was rejected, and why it matters

The obvious build is a `period_outcomes` table with a
`UNIQUE(entity, period_start)` constraint, so the nightly close job can be
re-run safely — LVTM-0001 explicitly warns that *"running it twice for the
same period must not spend two shields."*

That table would be **storing derived state**, which is what LVTM-0001
forbids. It is avoidable:

| Outcome | Derived from |
|---|---|
| `met` / `failed` | the Completion log (Habit) or Entry log (Allowance) vs. quota or bound |
| `paused` | the pause records |
| `shielded` | path-dependent, but a fold of history against the 10/25/50/100 thresholds — which is *what a shield is* |

`shielded` is the one that looks unstorable-without-caching, and it is not:
it depends on the whole prior sequence, but the whole prior sequence is
right there.

## What this buys

- **The nightly job mutates nothing.** It folds, compares against what it
  last told you, and sends. Idempotency stops being a data-integrity
  problem and becomes a *don't-double-text-me* problem, guarded by a
  `notifications_sent` table keyed `(kind, entity, period_start)`.
  Re-running the job cannot spend two shields because it cannot spend
  anything.
- **A missed night is a non-event.** If the box reboots at 11:58pm, the
  streak is still correct at 8am — it was never stored. Only the nudge is
  late. That is a far better failure mode than an idempotent mutator, and
  it is why the hosting decision in
  [LVTM-0005](./0005-single-vps-sqlite-tailscale.md) rests on availability
  rather than correctness.
- **Every number stays explainable.** "Your streak is 30 because these 30
  periods each closed `met`" is answerable at any moment, from data, with
  no trust in a counter's history.

## Where the work happens

**SQL produces the period-outcome sequence** — grouping Completions and
Entries into periods and comparing against quota or bound. **Python folds
that sequence** into streak, best and shields, because shield spending is a
stateful walk (earn thresholds, hold max two, auto-spend) that is miserable
as SQL and obvious as a loop.

This is where LVTM-0004's shared module physically lives:

```
core/outcomes.py   [met|failed|shielded|paused] -> streak, best, shields
```

It takes a list of outcomes and returns numbers. It imports no entity and
knows nothing about gyms or calories — which is the structural reason
`Habit` and `Allowance` never needed merging.

## For the next engineer

- **Performance is not a reason to break this.** Three years of a daily
  habit is ~1,100 rows; folding it is microseconds, and twenty tracked
  things is still nothing. There is no cache, deliberately.
- If a cache ever becomes genuinely necessary, LVTM-0001's rule binds: it
  needs a rebuild path **and** a test asserting the cache equals the fold.
  The cheap version of this decision is the one that rots.
- **Period boundaries are the subtle part**, not the folding — see
  [LVTM-0008](./0008-period-alignment-follows-reconciliation.md). Get the
  boundary wrong and every fold downstream is confidently wrong.
- `notifications_sent` is the **only** thing the nightly job writes. If a
  future change has it writing something else, that is the moment this ADR
  is being broken.
