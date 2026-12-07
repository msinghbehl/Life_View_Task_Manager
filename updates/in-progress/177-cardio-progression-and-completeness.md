# 177 — Cardio folds I: the next range, Completeness, cardio-only Cards

Status: ready-for-agent
Batch: cardio, slice 3a of [164](../backlog/164-design-cardio-is-part-of-training.md).
164's slice 3 is split in two: this ticket is 3a, and
[178](../backlog/178-cardio-gain-stall-coverage.md) is 3b (Gain, Stall, Coverage).
Builds on [175](175-cardio-schema.md) and [176](176-cardio-logging.md).
Decisions: [LVTM-0043](../../docs/adr/0043-cardio-is-a-bout-folded-like-a-set.md),
[LVTM-0033](../../docs/adr/0033-progression-is-a-fold-not-a-coach.md),
[LVTM-0034](../../docs/adr/0034-session-completeness-re-prices-the-habits-unit.md).

## Why

A cardio Slot opens at the same range forever, and a Session with cardio
grades only its sets. This ticket makes the range progress (0033's twin) and
counts a cardio Slot as one Completeness unit (0034's twin). Once Completeness
can grade cardio, a Card may hold only cardio, and this ticket lifts 175's
"keep a strength Slot" restriction.

# Implementation spec

## Decisions

- **D1. The next range: `core/training/cardio_progression.py`.**
  `next_cardio_prescription(conn, cardio_slot) -> {min_lo, min_hi, zone}`
  mirrors `prescription.next_prescription`:
  - Find `last`. It is the most recent finished, non-voided Session of this
    Slot's (card, exercise) pair whose id is greater than
    `seeded_after_session_id`, and that has a `prescribed_bout` for it. If
    there is none, return the Slot's own values.
  - **The top is reached** when any live Bout against that `prescribed_bout`
    has `duration_s >= min_hi * 60` and `zone <= prescribed zone`. Then
    progress: `last.min_lo + inc`, `last.min_hi + inc`, at the same zone.
    `inc` is the Slot's `increment`. NULL means the default of 5. An increment
    of 0 means an interval Slot, which always holds.
  - Otherwise hold at `last`'s frozen range. Being above the Zone holds even
    when the duration was long enough.
  - `cardio_progress_for_slot` returns the verdict
    (`progress` / `hold` / `above_zone` / `no_bout`) for the receipt. The rule
    has exactly one implementation.
- **D2. Session open.** `freeze_cardio_slots` (175 D6) writes
  `next_cardio_prescription`, not the Slot's own values. A Slot that has
  never been logged still opens at its own values.
- **D3. Completeness: `completeness.habit_day_completeness`.** The day's
  units are `prescribed_sets + n_prescribed_bouts`. The logged count is
  `logged_sets + Σ min(1, minutes_logged(pb) / pb.min_lo)` over the
  prescribed Bouts, where `minutes_logged(pb)` is the live Bouts' total
  `duration_s / 60` as an exact Fraction. The result is
  `min(1, logged / units)`, an exact `Fraction` with no floats. ⚠️ **A
  Session with no `prescribed_bout` must grade exactly as today, byte for
  byte.** Keep the strength arithmetic unchanged and add the cardio terms
  only when they exist. A standalone Bout is never read here (LVTM-0043).
  `session_detail` is at 299 lines, so put the cardio unit read in its own
  module.
- **D4. Cardio-only Cards are allowed.**
  - `refuse_emptying_card` now counts strength and cardio Slots, which
    reverts 175's amended D5.
  - `open_session` refuses only a Card that has neither kind.
  - A cardio-only Session has `prescribed_sets = 0` and `n_bouts > 0`, so its
    units are positive. The `prescribed <= 0` branch stays unreachable and
    its pragma stays.
  - The Card editor's Remove becomes available on the last strength Slot
    whenever the Card has a cardio Slot.
- **D5. Display.**
  - The next-Session preview and the open Session show the progressed range.
  - The finished-Session receipt shows each cardio verdict in one line, for
    example `Stationary Bike: top reached in Zone 2 — next 30–40 min`,
    `held — above Zone 2`, or `interval, holds at 20–20 min`.
  - Fix 176's follow-up: wherever a duration follows a date, render it as
    `20 min` (whole minutes) or `20:05 min`, never a bare `20:00`.
- **D6. The economy moves, and that is intended.** Completeness prices the
  gym Habit's XP and the heatmap Mark (LVTM-0034). A Session with cardio now
  grades cardio, and nothing else does. No live Session has cardio yet,
  because nothing with cardio is deployed.

## Tests

- **pytest, test-first.**
  - Progression:
    - each verdict;
    - an increment of 0 holds;
    - a NULL increment means +5;
    - progress applies to `last`'s frozen range, not to a Slot edited since;
    - a hand edit re-seeds;
    - a voided Session or Bout is ignored.
  - The freeze writes the progressed range.
  - Completeness:
    - half the range bottom in a cardio Slot gives `½` of its unit;
    - Bouts over the range bottom cap at 1;
    - strength and cardio units mix in one Session;
    - a cardio-only Card grades;
    - a standalone Bout on the gym day changes nothing.
  - Cardio-only Card open and refuse rules.
  - The 175 two-database replay test still holds for strength-only Sessions.
    Extend it: on a strength-only history, every day's Completeness is equal
    before and after this change.
- **Properties.** Extend `tests/formal/` through the
  `formal-verify-progression` skill, replaying Hypothesis-generated Bout logs
  through the real writers:
  - the next range never decreases;
  - it never moves on a Session with no qualifying Bout;
  - an increment of 0 never moves;
  - Completeness stays in `[0, 1]`;
  - a strength-only Session's Completeness equals the pre-change formula.
  Also run the `formal-verify-shown-peaks-are-folds` suite, because
  Completeness feeds the Level.
- **Playwright.** The receipt line and the preview range. The visual specs
  at the standard sizes, in both themes, for the receipt with a cardio
  verdict.
- **Journey.** Extend `train-cardio.mjs` to finish a Session whose Bout
  reaches the top in Zone, then assert that the next Session's
  `prescribed_bout` has the range plus 5.

**Mutation proofs:**
1. The top test ignores the zone.
2. A NULL increment is treated as 0.
3. Completeness counts a standalone Bout.
4. Completeness drops the `min(1, …)` cap on the cardio unit.
5. `refuse_emptying_card` goes back to strength only, so the cardio-only
   test goes red.

Gate: `scripts/verify-all` green; cite the `.verify-runs/` file.

## Out of scope

Gain, Stall, Coverage (178). Change set lines (179). The cardio Habit
auto-tick question.

## Decided 2026-12-07 (orchestrator, on the implementer's open question)

- **D3 amended: in a Session with cardio, logged sets are capped at the
  prescribed count.** The mixed formula is `(min(logged_sets, prescribed_sets)
  + Σ cardio units) / (prescribed_sets + n_bouts)`. Otherwise 4 of 3 sets plus
  no ride grades 1, so extra sets buy a missed cardio unit, the mirror of the
  long-ride-covers-missed-sets hole the cardio cap closes. A strength-only
  Session is unchanged (C6 still holds).
- A cardio-only Session's open bar does not say "0 of 0 sets". It counts Bouts
  instead (e.g. "0 of 1 bouts").

## Comments

**2026-12-07 — accepted by the orchestrator at `d1817e7`** (feature `c484a5c`
+ fix). Implementer's `verify-all` PASS 54 steps on the final tree
(`.verify-runs/verify-all-2026-12-07T16-16-38Z.txt`; pytest 5240 passed / 19
skipped, Playwright 1532 passed, `train-cardio` both devices; `tests/formal`
14 passed incl. shown-peaks). Re-verified by hand: mutants "drop the mixed
set cap" (1 red) and "top test ignores zone" (2 red), each restored. Receipt
snapshot read.

Departures accepted: equal-ended range reads `20 min`; `no_bout` and plain
hold wordings; an interval that reached the top is `hold` + `interval: true`;
`above_zone` only when long enough; the `min` formatter applies to every Bout
line; the receipt verdict uses the frozen `prescribed_bout` with the live
increment; "N of M bout(s)" pluralises on M; the 175 keep-a-strength-Slot test
was removed (this ticket reverses it).

**Follow-up, carried into 178:** the receipt line's "Zone 2" sets the digit in
the text face (LVTM-0036: every figure in the mono face). Also: the Card
editor (`/programs/{id}/next`) shows a cardio Slot's own values, while strength
Slots show progressed ones. Make them consistent.
