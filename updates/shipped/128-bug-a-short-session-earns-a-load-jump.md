# 128 — Bug: a Session cut short still earns a load jump

Status: shipped 2026-11-07 (branch `gym-opengym-ideas`)
Raised by: comparing our progression rule with openGym's, 2026-11-07
Batch: gym ideas from openGym (128–136)

## What happens

`core.training.progression_rule.progress_from_log` never receives
`target_sets`. It asks only whether every set you *logged* reached
`rep_hi`. Prescribe 3 × 8–12 at 135 lb, log one set of 12 at RIR 3, leave:

```
>>> progress_from_log(rep_lo=8, rep_hi=12, load=1350, equipment='barbell',
...                   logged_reps=[12], rir=3)['summary']
'12 at 135 lb — earned the jump to 145 lb'
```

Two increments for a third of the work. The economy already reads it
correctly: LVTM-0034's Completeness prices that day at 1/3. So the XP says
"you did a third" while progression says "you earned the jump". openGym's
rule states the honest reading we're missing: *a set never checked off is
a miss; fewer sets than prescribed is a miss.*

## Fix

A Session progresses only if **every prescribed set** was logged at
`rep_hi` or better. Fewer live logged sets than `target_sets` holds.

# Implementation spec

## Decisions

- **D1. `progress_from_log` takes `target_sets: int` as a required
  keyword.** No default: a default would let a caller silently keep the
  old behaviour. Validate it like the other inputs: an `int`, not a
  `bool`, `> 0`, else `ValueError`.
- **D2. Rule order.** (1) no logged set → `hold/no_data`, unchanged.
  (2) **new:** `len(logged_reps) < target_sets` → `hold`, `reason:
  "incomplete"`, summary `held — 1 of 3 sets`, `increments: 0`,
  `next_load: load`, `next_rep_lo/hi` unchanged, `next_target_reps:
  rep_hi`, `basis` as the other holds. (3) any set below `rep_hi` →
  `hold/short`, unchanged. (4) the progress paths, unchanged.
  Incomplete is checked before short: the missing set is the bigger fact.
- **D3. More sets than prescribed changes nothing.** Every logged set
  must still reach `rep_hi`; an extra set neither helps nor hurts.
- **D4. Callers pass the prescription's own count.**
  `progression._progress_for_prescribed_set` passes
  `prescribed_set["target_sets"]` (the frozen value, LVTM-0032, never the
  live Slot's). `progress_for_slot`'s no-history path passes
  `slot["target_sets"]`.
- **D5. `stall` needs no change.** An incomplete Session is a hold, so
  two in a row are a stall. That is intended: openGym's *"missed reps
  never add load, stalls trigger a deload"*.
- **D6. Docs.** Update the rule table in both module docstrings and in
  LVTM-0033's code block: `all prescribed sets at rep_hi`, plus a line
  `fewer sets than prescribed -> HOLD`. Append a dated amendment note at
  the bottom of LVTM-0033 naming this ticket.
- **D7. Size budget.** `core/training/progression_rule.py` is 271 lines
  and must stay under 300. If it would not, trim docstring prose, not
  logic.

## Tests (in `tests/test_progression.py`, matching its style)

1. 3 prescribed, 1 logged at 12, RIR 3 → `hold`, `reason == "incomplete"`,
   `next_load` unchanged, summary contains `1 of 3 sets`. Through the DB
   (`progress_for_slot` on a finished Session), not only the pure
   function.
2. 3 prescribed, 2 logged at rep_hi → hold/incomplete.
3. 3 prescribed, 3 logged at rep_hi → progress (the boundary).
4. 3 prescribed, 4 logged at rep_hi → progress.
5. 3 prescribed, 3 logged, one voided → incomplete (voided sets don't
   count, since `_logged_reps_and_rir` already filters them).
6. Two consecutive finished incomplete Sessions → `stall` is True.
7. Pure function: `target_sets=True`, `0`, `-1` each raise `ValueError`.
8. Update every existing direct `progress_from_log(...)` call in the tests
   to pass `target_sets`.

**Mutation proof required** (the validator runs these, then restores):
delete the new check → tests 1, 2, 5 fail; change `<` to `<=` → tests 3
and 4 fail.

## Out of scope

- Ticket 129 (the earned load reaching the next Session).
- Which load the rule bases its jump on when you log a different load from
  the prescribed one. Still the prescribed load.
- Any web change: nothing reads `reason`, and the summary already renders.

## Comments

**Shipped 2026-11-07** (`7885bd5`, plus the D4 test). 41 progression
tests; full suite 4079 passed + the known strict xfail; ruff clean.

Mutation proof, run by the orchestrator:
- check disabled → 4 fail (1 of 3, 2 of 3, voided set, stall);
- `<` → `<=` → 18 fail (the 3-of-3 boundary and every existing full
  Session);
- `target_sets` read from the live Slot → only
  `test_the_frozen_set_count_judges_the_session_not_the_live_slot` fails.
  The validator found this gap: nothing previously held D4.

Spec correction: test 4 (4 of 3) cannot catch the `<=` mutant; test 3
alone covers that boundary.

Behaviour change noted by the validator: mid-workout, the readout now
says `held — 1 of 3 sets` until every prescribed set is logged, so the
"set the increment" prompt on a machine Slot appears only once the
exercise is done. Previously it could appear after one set, which was
the bug.
