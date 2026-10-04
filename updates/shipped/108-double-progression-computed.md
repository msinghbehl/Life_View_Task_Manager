# 108 — Double progression, computed

Status: ✅ **SHIPPED 2026-10-03** — `54133c4` `d12b061`

> Double progression as a fold, no LLM. ⚠️ Shipped functionally inert and was completed immediately: 17 of the 27 seeded Slots read `needs_increment` forever until migration `0033` added the per-Slot override.
>
> Part of the strength-training build; the full commit table and the
> live state are in [TRAINING-BUILD.md](../shipped/TRAINING-BUILD.md).

Original status below.

Status: **ready-for-agent** — designed 2026-09-27
Settles: [LVTM-0033](../../docs/adr/0033-progression-is-a-fold-not-a-coach.md)
Depends on: **107**

The fold that decides what you lift next. No LLM, no stored suggestion — a
rule, over the Set log, recomputed on every read.

## The rule

```
progress(slot) reads that Slot's most recent finished Session:

  every set at rep_hi  and RIR 3+   ->  load + 2 increments,  target reps -> rep_lo
  every set at rep_hi  and RIR 0-2  ->  load + 1 increment,   target reps -> rep_lo
  any set below rep_hi              ->  HOLD load and target
  no logged set at all              ->  HOLD (nothing was observed)

stall(slot) = the load has been held on two consecutive finished Sessions
deload_candidate(program) = more than one Slot stalled at once
```

Sources: *add 1–2 reps per week on main compounds, or add load on reaching the
top of the range* is the standard double-progression statement; the RIR term
uses **2–3 RIR** as the sustainable band, with 1–3 RIR producing hypertrophy
comparable to training to failure at lower fatigue cost. The stall criterion
follows the surveyed practice that *repeating the same weight on more than one
lift across sessions* indicates accumulated fatigue, and that
[deloads land every 5.6 ± 2.3 weeks](https://pubmed.ncbi.nlm.nih.gov/38499934/).

## The increment

Derived from the Slot's equipment class, overridable per Slot:

| equipment | increment | note |
|---|---|---|
| `barbell`, `e-z curl bar` | `50` (5 lb) | smallest pair of plates |
| `dumbbell` | `50` (5 lb) | per hand; apartment racks usually step 5 |
| `machine`, `cable` | `1 pin` | see below |
| `body only`, `bands` | **no load step** | progress on reps only |

⚠️ **A machine's pin is not a weight**, and guessing one is how a plausible-
looking wrong number gets under a barbell. Store `increment` on the Slot with a
nullable default, and on the first `+1 increment` for a machine Slot with no
increment set, **ask** rather than assume — the same instinct as *never write an
Entry against zero Allowances* (04 D2): ask instead of guessing.

⚠️ For `body only` / `bands`, `+1 increment` must mean **`rep_hi + 1`**, not a
load change. Otherwise the fold silently does nothing on every bodyweight Slot
and the user sees a progression feature that never progresses.

## e1RM, and what it is not

Show `e1RM` per exercise from the best logged set, using **Epley**
(`load × (1 + reps/30)`), which outperformed Brzycki in validation and is
accurate to roughly ±5% in the 2–10 rep range — so **render it only for sets of
10 reps or fewer** and label it an estimate. It is display and trend only: the
progression rule above never reads it.

⚠️ **A PR is `max(fold)`, not a stored high-water mark.**
[LVTM-0027](../../docs/adr/0027-high-water-marks-are-stored-folds-are-not.md)'s
test is that a peak is *"derived from history as it was believed at the time"* —
a lift PR fails it: voiding a set that never happened **should** lower the PR,
and no XP hangs on the number. So no `best_e1rm` column anywhere. Before adding
one, re-read 0027.

## Surfacing it

On `/train`, under each exercise: the target, and **the logged sets that
produced it** — `↑ 10,10 at 12 lb — earned the jump`. A number with no visible
cause is indistinguishable from a guess, which is the whole argument of
LVTM-0033.

A stalled Slot reads `held — 8,8 of 10` and costs **no XP**
([LVTM-0014](../../docs/adr/0014-structure-punishes-the-economy-rewards.md):
structure punishes, the economy rewards).

## Tests

1. **All sets at top, RIR 3+ → two increments; RIR 0-2 → one.** Both directions,
   both asserting the reps target dropped to `rep_lo`.
2. **One set short → hold.** Including the 2-of-3 case and the all-but-last
   case.
3. **A bodyweight Slot progresses reps, never load.** *Mutant: apply a load
   increment; the test must fail.*
4. **A machine Slot with no increment set asks instead of guessing** — the fold
   returns an explicit "needs increment" state, never a number.
5. **Stall needs two consecutive holds**, and one bad session is not a stall.
6. **`deload_candidate` needs more than one stalled Slot.**
7. **Nothing is stored.** Assert no table gains a suggestion column, and that
   voiding the last Session's sets returns the suggestion to its prior value.
8. **e1RM is hidden above 10 reps** and labelled an estimate below it.
9. **No `best_e1rm` exists.** Log a PR, void it, assert the displayed PR falls.
   *This is the test that documents the LVTM-0027 reading.*
10. **No LLM is called.** Assert the OpenRouter client is never constructed on
    any progression path — and place the spy on the module the call would be
    made **from**.
