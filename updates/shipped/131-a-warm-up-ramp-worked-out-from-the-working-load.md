# 131 — A warm-up ramp worked out from the working load

Status: shipped 2026-11-07 on branch `gym-opengym-ideas`
Batch: gym ideas from openGym (128–136)
Blocked by: [129 — the load you earned opens your next Session](./129-the-earned-load-opens-the-next-session.md)

Each heavy exercise on `/train` shows the warm-up sets to do before its
working sets, computed from the working load: the bar for 10, then rising
sets, rounded **down** to a weight you can load, never at or above the
working load. A light isolation exercise gets none. Borrowed from
openGym's `warmup-ramp.js`.

Constraints:

- **Display only.** Warm-ups are never logged as sets, so LVTM-0034's
  Completeness, coverage and progression cannot move.
- A fold over the working load and the equipment, recomputed every read.
  Nothing stored.
- Rounding uses 132's loadable weights once that ships; until then, the
  equipment class's increment.

# Implementation spec

## Decisions

- **D1. Who gets warm-ups: `exercise.mechanic == 'compound'`, a load
  above 0, and equipment that carries load** (not `body only`, not
  `bands`, not NULL). We have the `mechanic` field that openGym lacks
  (its generator guesses compound-vs-isolation from the exercise name),
  so read it, never the name. In the live Program that is 11 Slots
  (Leg Press, Hack Squat, Goblet Squat, the presses and rows); isolation
  lifts warm up on their first working set. A load of 0 (ticket 112's
  "pick your weight") gets none: there is nothing to ramp from.
- **D2. The ramp: two rungs, 50% × 8 then 75% × 4** of the working load.
  A fixed shape, no tuned "heavy/medium/light" thresholds. A rung that
  rounds to 0, equals the previous rung, or reaches the working load is
  dropped, so a very light working load yields one rung or none.
- **D3. Rounding is always down**, to the Slot's step: `slot.increment`
  when set, else the equipment-class step
  (`progression_rule.LOAD_INCREMENT_BY_EQUIPMENT`), else 5 lb (`50`) for
  machine/cable/kettlebells with no known step. A warm-up doesn't need
  the exact stack pin, and rounding down can never put a warm-up above
  where you're going.
- **D4. A pure function, in Python.** `core/training/warmup.py`:
  `warmup_ramp(*, load, mechanic, equipment, step) -> list[dict]`, each
  `{"load": int, "reps": int}`, scaled integers (LVTM-0007). No DB access,
  nothing stored. It is display-only, so Completeness (LVTM-0034),
  coverage and progression never read it.
- **D5. Served with the Session.** `GET /sessions/{id}` and the open
  branch of `GET /sessions/today` add `warmups` to each exercise,
  computed from that exercise's **frozen** `prescribed_set.load`
  (LVTM-0032) and the live Slot's step. Update the TypeScript type in
  `web/src/lib/trainingApi.ts`.
- **D6. The web shows it as one line, not chips.** In `ExerciseBlock`,
  under the target line, only while this exercise has no logged set this
  Session: `Warm up  25 lb × 8 · 35 lb × 4`, figures in `--font-num`
  with tabular numerals, `--ink2`. Nothing to tap: warm-ups are never
  logged. No line when `warmups` is empty.

## Tests

Python (`tests/test_131_a_warm_up_ramp.py`):
1. Compound dumbbell at 50 lb, step 5 → `[25 × 8, 35 × 4]` (37.5 rounds
   down to 35).
2. Isolation at any load → `[]`.
3. Compound `body only`, and compound with load 0 → `[]`.
4. Compound machine with no increment → rounds down to 5 lb.
5. A Slot `increment` override is the step used.
6. Very light (compound, 10 lb, step 5) → `[5 × 8]` only (75% = 7.5
   rounds to 5, equal to the previous rung, dropped).
7. No rung ever ≥ the working load (parametrised over loads 5–500 lb and
   steps 5/10/25 lb).
8. API: `GET /sessions/{id}` carries `warmups` from the frozen load:
   edit the Slot's load after opening, and the warm-ups don't move.

e2e (`web/tests/e2e/training.spec.ts` + fixtures):
9. A compound exercise shows the warm-up line; an isolation one doesn't.
10. The line disappears once that exercise's first set is logged.

**Mutation proof:** (a) round up instead of down → 1 and 7 fail;
(b) drop the `mechanic` check → 2 fails; (c) compute from the live Slot
instead of the frozen load → 8 fails.

## Out of scope

- Warm-up preferences per Slot ("own" / "none"), and barbell plates (132).
- Logging warm-up sets.

## Comments

**Shipped 2026-11-07.** `core/training/warmup.py` (pure `warmup_ramp` +
`session_warmups`), served as `warmups` on each exercise of `GET
/sessions/{id}` and the open branch of `GET /sessions/today`, rendered
under the target line until the exercise's first set is logged. 10 Python
tests; full suite 4109 passed + the known strict xfail; ruff, tsc, oxlint
clean; e2e 827 passed before the 6 snapshot updates, and the affected specs
96 passed after them.

Mutation proof:
- round up instead of down → 1, 4, 5, 8 fail (implementer). Test 7 can't
  catch it: the `rung >= load` guard already drops any rung that rounds
  up to the working load, so the spec's "1 and 7" was wrong about 7;
- `mechanic` check dropped → only 2 fails (re-run by the orchestrator);
- warm-ups from the live Slot's load → only 8 fails (re-run by the
  orchestrator).

Snapshots updated deliberately, 6 and no others, after inspecting both
themes: `availability.visual` "/train flagged exercise" (4) and
`training.visual` "open session (partly logged)" (2). Each gains only the
warm-up line, e.g. Back Squat 185 lb → `90 lb × 8 · 135 lb × 4`.

`trainingApi.ts` is ratchet-pinned at 307 lines, so its header comment was
reflowed to make room for the `warmups` type.
