# LVTM-0027 — High-water marks are stored; folds are not

> ⚠️ **Superseded by [LVTM-0040](./0040-every-record-is-the-truth-of-the-log.md) (2026-11-30): no peak is stored. A Best and the Level are folds, and the three columns below are dead.**

Decided 2026-08-30 in
[16 — Backdating restores the streak but not the XP](../../updates/shipped/16-backdating-cannot-restore-xp.md)
(D3). Generalises [LVTM-0006](./0006-nothing-derived-is-stored.md)'s single
carve-out into a rule, and ⚠️ **amends
[LVTM-0012](./0012-xp-is-windowed-growth-from-a-baseline.md)** — the Level can
never fall **except on a Correction**.

**A number that must never fall cannot be a fold, because a fold falls when
history is repaired. Store the peak; fold everything else. There are exactly
three such numbers, and [LVTM-0025](./0025-a-correction-differs-a-backfill-completes.md)
governs all three identically.**

```
best_streak      per Habit          -- LVTM-0006's original carve-out
best_streak      per Allowance      -- 10, same rules one entity over
xp_high_water    global scalar      -- new: the peak of Σ Δ>0

normal advance   ->  max(stored, fold)
BACKFILL         ->  max(stored, fold)     -- held, never lowered
CORRECTION       ->  fold                  -- re-folded, may FALL
```

## Why the Level needed protecting once XP became a fold

[LVTM-0026](./0026-the-economy-is-a-fold-not-a-ledger.md) turned the economy
into a fold. LVTM-0012 defines `level = min(100, ⌊√(Σ Δ>0)/A⌋)` and says *"the
Level is the sole exception, and it can never fall."*

That was true for free while the Ledger was append-only: a positive row could
never leave. As a fold it is false. **14 D1's Cap backfill revokes a fake
`met`, the `+10` vanishes from `Σ Δ>0`, and the Level ticks down because you
honestly logged yesterday's forgotten dinner.** That is 09 D8's honest-logging
tax — refused on overshoot, refused again on body weight (13 D5), refused a
third time on `best_streak` (15 D8) — arriving on a fourth gauge.

So something must be stored. The interesting part is that the rule for moving
it already existed and did not have to be invented.

## The rule is LVTM-0025 verbatim, which is why this is a reuse

15 D8 established that `best_streak` is **not** `max(fold)`: it is the maximum
over live history *except that a backfill never lowers it*. Written out, that
is the three-branch rule at the top of this ADR — and applying it unchanged to
the XP peak is the whole of this decision.

The consequence is a cleaner statement of LVTM-0006 than *"one exception"*.
The exceptions were never arbitrary; they are all the **same kind of thing**:

| | The fold | The high-water mark |
|---|---|---|
| Habit | `streak` | `best_streak` |
| Allowance | `streak` | `best_streak` |
| Economy | windowed `growth` | `xp_high_water` → the **Level** |

Nothing derived is stored. A **peak** is not derived from live history — it is
derived from history *as it was believed at the time*, which is exactly the
information a fold over the current log cannot recover. That is why these
three resist LVTM-0006 and nothing else does.

## Store the peak XP, not the peak Level

`xp_high_water` holds the peak of `Σ Δ>0`, not the integer level computed from
it. LVTM-0012 deliberately keeps the curve constant tunable — *"`A` and the
window defaults are tunable… acceptable only because the Level is presentation
over a fold."* Storing the integer would freeze that out and lose the distance
travelled inside the current level. Storing the XP keeps the Level exactly
what LVTM-0012 says it is: presentation over a fold.

It is **global and single-number**, per LVTM-0012's standing rule. There are
no per-Area levels and therefore no per-Area high-water marks.

## Why a Correction is allowed to lower it

LVTM-0012 said the Level *"can never fall"* against two threats — **inactivity**
(a lazy month is a smaller window, not a confiscation) and **losses** (it folds
positive deltas only). Neither is a Correction.

A Correction is a third thing: a claim that the past was **fictional**. 15 made
this exact call for `best_streak` — *"a record set against a mistyped bound
should not survive"* — and the same reasoning applies with no adjustment. A
level reached on XP earned against a Cap you mistyped as 24,000 kcal was never
real, and holding it would make the one unwindowed number in the system the
one number allowed to be false.

So the amendment is narrow and should be read narrowly: **never falls, except
on the one act that says it was never true.**

## For the next engineer

- **Every write branch has an author, and none of them is the nightly job.**
  The ordinary advance rides the Completion or Entry; the two repair branches
  ride the Correction or Backfill. 03 D8's pure notifier survives untouched,
  which is the property that makes a missed night a non-event.
- **Before storing any new number, ask whether it is a peak.** If it is not,
  it is a fold and LVTM-0006 forbids storing it. If it is, it belongs here and
  inherits LVTM-0025's three branches without needing its own argument.
- **Never let a Backfill lower one of these three.** It is the same sentence
  in LVTM-0025, and it is the reason the fold in
  [LVTM-0026](./0026-the-economy-is-a-fold-not-a-ledger.md) is allowed to move
  freely: the records are what is being protected, not the live figures.
- **A high-water mark is not an audit trail.** It records one number, not the
  history that produced it. If something wants to know *when* the peak was
  reached, that is a fold over the log, not a second column here.
