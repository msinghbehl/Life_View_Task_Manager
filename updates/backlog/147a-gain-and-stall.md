# 147a — The Gain, and a Stall that reads it

Status: backlog
Parent: [147](147-make-the-gym-commitment-loud.md) (grilling outcome, decisions 6–8)
Decision: [LVTM-0039](../../docs/adr/0039-a-gain-beats-the-three-week-best.md)
Glossary: **Gain**, **Stall** in `CONTEXT.md`

## Why

The user's standard of progressive overload is *every exercise gains every
2 weeks* (more reps at the same weight, or more weight). 147b's strength
Checkpoints, 147c's Today block and 147d's Countdown all read it. Today the
code has no Gain, and its Stall ("load held twice") calls more reps at the
same weight a stall.

# Implementation spec

## Decisions

- **D1. One new module, `core/training/gain.py`, pure folds over the live
  set log.** No column, no table, nothing stored (LVTM-0006; a Gain is not a
  peak). It never constructs a model client (LVTM-0033).
- **D2. A set's strength.** Per exercise kind:
  - **timed** (`exercises.is_timed`, ticket 155): seconds (`reps`);
  - **bodyweight** (`core/training/bodyweight.py`, ticket 144; the
    exercise as logged, load 0 meaning bodyweight): reps;
  - **weighted**: an uncapped Epley estimate, `load * (1 + reps/30)`, used
    only to compare. Add it beside `epley_e1rm` in `progression_e1rm.py`
    (e.g. `epley_strength`), leaving `epley_e1rm`'s display gate (`None`
    over 10 reps) untouched. Keep it in scaled integers or exact fractions;
    never a float compare that can flip on rounding (LVTM-0007's spirit).
- **D3. The bar.** For a Session S and exercise E: the strongest live logged
  set of E (D2's measure; ties go to the heavier set) in finished **or open**
  Sessions whose `occurred_on` is in the 21 days before S's `occurred_on`
  (`[S − 21 days, S)`), **excluding S itself**, across every Card and
  Program. No such set means **no bar**.
- **D4. A Gain.** A set in S is a Gain over the bar iff:
  - **timed / bodyweight:** its reps (seconds) exceed the bar's;
  - **weighted:** its load ≥ the bar's load, its reps ≥ **3**, and its
    strength (D2) > the bar's strength.
  S **has a Gain on E** iff any of its live sets of E is one. With **no
  bar**, S has no Gain: the first Session of an exercise (or the first after
  a 3-week break) sets the bar, it does not beat one.
  Check against the user's table (bar 100 × 10): 100 × 11 ✓, 105 × 9 ✓,
  105 × 8 ✗, 110 × 7 ✓, 115 × 5 ✓, 120 × 4 ✓, 130 × 3 ✓, 140 × 1 ✗,
  90 × 15 ✗. These are the acceptance test, verbatim.
- **D5. The next Gain, as numbers** (decision 6's "the numbers"). For an
  exercise, from its bar as of `today` (21 days before and including today):
  the fewest reps that would count at the bar's load, and at each of the next
  three loadable steps up (step = the Slot's resolved increment, as the
  progression rule resolves it; for bodyweight/timed, just bar + 1). Return
  plain data, e.g. `[(1000, 11), (1050, 9), (1100, 7), (1150, 5)]`.
- **D6. The 2-week rule, per exercise, as of a date.** `last_gain_on(conn,
  E, today)` = the most recent `occurred_on` of a Session with a Gain on E,
  or `None`. `window_start(conn, E, today)` = `last_gain_on`, else the first
  `occurred_on` E was ever logged. `gain_due_on` = `window_start + 14 days`;
  it is **missed** when `today > gain_due_on`. Exercises in scope are those
  on the live Program's live Slots (a swapped-out exercise drops out).
  Return plain data per exercise; colours and copy belong to 147c/147d.
- **D7. Stall reads Gains** (LVTM-0039). `progression.stall(slot)` becomes:
  the Slot's two most recent finished Sessions (same
  `_recent_finished_prescribed_sets_for_slot`, unchanged) each have **no
  Gain** on the Slot's exercise. Fewer than two finished Sessions is never a
  Stall (unchanged). `deload_candidate` is unchanged in shape (more than one
  stalled Slot). Update the module docstring's rule block, and
  `core/training/block.py`'s and `block_review.py`'s prose if they restate
  the old rule. **The prescription rule (`progress_for_slot`,
  `next_prescription`) does not change at all.**
- **D8. Read surface.** One read route for the later tickets and for a
  check now: `GET /programs/{id}/gains?today=` (or folded into
  `/programs/{id}/next` if that reads more naturally; keep `api.py` from
  growing) returning, per in-scope exercise: name, kind (weighted /
  bodyweight / timed), bar (load, reps, date), last Gain date,
  `gain_due_on`, missed, and D5's next-Gain list. No UI in this ticket.

## Tests

- Unit (`tests/test_147a_gain.py`): D4's table verbatim; bodyweight and
  timed comparisons; the 21-day window edges (a set on day −21 is in, −22
  out; the same Session never counts as its own bar); ties; a voided set is
  never a bar nor a Gain; an open Session's sets count; a 3-week gap means
  the next Session has no bar and no Gain; D5's numbers for 100 × 10 with a
  5 lb step are `[(100,11),(105,9),(110,7),(115,5)]` (scaled ×10).
- Stall: more reps at the same load in each of two Sessions is **not** a
  Stall (it was before; write this test first and watch it fail on the old
  rule); two Sessions with no Gain is; a missed gym week between them does
  not change the answer; `deload_candidate` with two such Slots is true.
- `formal-verify-progression` (`tests/formal/`): add properties that a
  Gain's set is never lighter than its bar, never under 3 reps (weighted),
  and that adding a strictly weaker set to a Session never creates a Gain.
  Run the whole skill.
- **Live-copy proof** (scratch `.backup` only): for Card A/B/C's exercises,
  print bar, last Gain, `gain_due_on`, next Gain numbers as of 2026-11-14.
  Leg Press should read bar 220 × 13 (2026-11-12; it outranks that day's
  160 × 20), no Gain yet (session 2 was its first Session, so it had no
  bar), `gain_due_on` 2026-11-26.
- **Mutation proofs:** drop the 3-rep floor; allow a lighter set; compare
  against the previous Session instead of the 21-day best; let a Session be
  its own bar; revert Stall to "load held twice". Each must turn a named
  test red.
- `scripts/verify-all` green, its summary file cited (CLAUDE.md).

## Out of scope

- Any UI, push or Checkpoint (147b–d).
- Changing what the next Session opens at.
