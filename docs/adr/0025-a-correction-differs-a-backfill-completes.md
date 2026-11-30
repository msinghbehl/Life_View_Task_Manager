# LVTM-0025 — A correction says the past was different; a backfill says it was incomplete

> ⚠️ **Amended by [LVTM-0040](./0040-every-record-is-the-truth-of-the-log.md) (2026-11-30): a Correction and a Backfill stay two named acts, but neither is held back: a Best is a fold, so both move a record whichever way the log says.**

Decided 2026-08-30 in
[15 — Versioning the counterfactual](../../updates/shipped/15-versioning-the-counterfactual.md)
(D7–D9).

**Exactly two acts can change a closed period's verdict, and both are
explicit user writes.**

```
CORRECTION   "it was never 2400, I typed it wrong"
             -> edit the version in force, in place
             -> history re-folds; Best may FALL

BACKFILL     "I went to the gym Monday, logging it Tuesday"
             -> append a Completion / Entry with a past date
             -> history re-folds; Best is HELD
```

Everything else is frozen.
[LVTM-0024](./0024-anything-the-closed-period-fold-reads-is-versioned.md)
closed the set: an ordinary retune appends a version and touches no closed
period at all.

## Why the distinction is the load-bearing part

The two acts make **different claims about reality**, and every downstream
rule follows from which claim is being made.

A correction says the recorded past was *wrong* — so anything derived from it
was never real either, and a record set against a mistyped bound should not
survive. A backfill says the recorded past was *incomplete* — so the period
genuinely was what it now says, and you are completing the log rather than
rewriting it.

That is why **`best_streak` re-folds and may fall on a correction, but is
never lowered by a backfill.** The second half is not a courtesy; it is
09 D8's argument on a different gauge. 14 D1 made a Cap backfill able to turn
a `met` period into a breach, so a falling Best would mean *logging yesterday's
forgotten dinner costs you a 200-day record you actually earned*. 09 D8
refused to price overshoot for exactly this reason — *"scaling the hit by
overshoot taxes accurate logging, and the whole system runs on honest logs"* —
and 13 D5 refused to streak body weight on the same grounds. Third gauge, same
failure.

⚠️ `best_streak` therefore remains
[LVTM-0006](./0006-nothing-derived-is-stored.md)'s single stored exception. It
is *not* `max(fold)`: it is the maximum over live history **except that a
backfill never lowers it**. A pure fold would be tidier and would let the
column be deleted; it would also tax honest logging, so the exception stays and
now has a stated rule for when it moves.

## Correcting is an UPDATE, and that is deliberate

A version row is **edited in place**, not voided-and-reappended. The fold
returns identical numbers either way — the only difference is whether the old
value stays recoverable, and in a single-user system with no audit requirement
that is cheap.

⚠️ **The weight therefore lands entirely on the UI, and it must be honoured.**
An in-place edit and an append are indistinguishable at the point of use; if
the app does not force the choice, the default silently becomes *rewrite
history*, which is LVTM-0024's bug with extra steps.

- **Superseding is the default.** The ordinary edit form always appends at
  `effective_from = edit day + 1` and says so plainly — *"takes effect
  tomorrow, 31 Aug."* Misclicking gets you the harmless outcome.
- **Correcting is a separate, quieter action** on the version-history strip
  — *"this was wrong"* against a specific row. Rewriting history stays
  something you have to mean.
- **Never infer which was meant.** A threshold deciding that `2400 → 240`
  "looks like a typo" is a tuned number making an irreversible choice about
  your history, and it is wrong for anyone genuinely cutting hard.

The version-history strip is not optional: it is the only honest way to read a
long streak, and it is where correction lives.

> ✅ **Clarified 2026-08-30 by
> [17 — Forms, sheets & the correction affordance](../../updates/shipped/17-forms-sheets-and-corrections.md)
> D3** — "quieter" does not require *hiding* the affordance behind a text link
> or burying it inside the version-history strip. A correction action can be
> named and always visible as long as its visual weight stays secondary to the
> ordinary edit action — smaller, outlined, never the primary button. An early
> draft gave both actions equal weight specifically to test this, and
> confirmed the risk: equal weight reads as "these are two normal ways to
> edit," which is exactly the inference this ADR forbids the app from
> inviting.

## Where this leaves the Ledger

⚠️ **This ADR states the boundary. It does not price it.**

> ✅ **Priced 2026-08-30 by
> [LVTM-0026](./0026-the-economy-is-a-fold-not-a-ledger.md) and
> [LVTM-0027](./0027-high-water-marks-are-stored-folds-are-not.md)** — and not
> in the way this section anticipated. 16 did not find an author for a
> compensating row; it found that **the Ledger's bakedness had already been
> dismantled** by 09 D6's versioned rates and LVTM-0024's widening of them, so
> the table is **deleted** and XP folds. The disagreement described below
> cannot occur. What survives of this section is its instinct: the *records*
> are what a backfill protects, and LVTM-0027 makes that a rule over all three
> high-water marks rather than a fact about `best_streak` alone.

A re-folded verdict still disagrees with a booked Ledger row — the streak
widget says 47 while the XP window says you lost a quarter of it — because
03 D7 makes Ledger rows immutable and 09 never decided whether compensating
rows exist.

What this ADR supplies is the thing
[16](../../updates/shipped/16-backdating-cannot-restore-xp.md) said it lacked:
a **named author** for the repair write. The set of history-moving acts is now
closed at two, both of them user writes that a compensating row can ride. 16
prices each case; it no longer has to first work out what the cases are.

## For the next engineer

- **Ask which claim is being made.** *Different* or *incomplete* decides the
  rule every time. If a new operation fits neither, it should probably not be
  able to move a closed verdict.
- **Never let a backfill lower anything.** Late logging must always be safe,
  or the logs stop being honest and every fold in the system degrades.
- **Do not add a staleness bound on repair** without an argument against a
  stated number. 14 D7 refused a tuned threshold for *asking*; whether *paying*
  needs one belongs to 16.
