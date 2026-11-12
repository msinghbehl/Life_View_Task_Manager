# 146 — A jump builds on the load you lifted, not the plan

Status: shipped on branch `gym-opengym-ideas`, 2026-11-10
Batch: first live gym session feedback (137–146)
Found by: 143's formal property P1b (strict xfail), reproduced by hand.

## The bug

Past the 14-day calibration window, double progression added the jump to the
frozen `prescribed_set.load`, whatever the sets were lifted at. Planned 140 lb
leg curls, lifted 10, 10 at 120 lb: the next Session opened at **145 lb**, 25 lb
over anything lifted that day. 139 D3 had closed this only for a prescribed 0.

## The user's decision (2026-11-10)

"Jump from what you lifted": 120 → 125, and 150, 150 → 155.

## What changed

`core.training.progression._lifted_base` feeds the rule the load **every** live
set reached: the lightest set above 0. A stray 0 among loaded sets is ignored,
since 0 means bodyweight, so one mis-tap can never open the next Session at
5 lb. Every set at 0 means it was done at bodyweight, so the base is 0. With
nothing logged, the base is the prescription. A **hold** also keeps the
lifted load (by the same rule, the user's "only builds on weights you really
did"). Calibration (139) is untouched: the live-copy prediction is unchanged
(35/140/35/17.5/100/100/40/0/0).

## Proof

- `tests/test_146_jump_from_the_load_lifted.py`: 6 cases (at the plan, lighter,
  heavier, mixed, stray zero, hold). 4 were red on the old code for the right
  reason.
- Formal: P1 restated to this rule and P1b's strict xfail removed;
  `LIGHTER_PAST_WINDOW` stays pinned on P1.
- Mutants: (a) build on the plan fails 4 unit cases **and** P1; (b) build on
  the heaviest set and (c) a stray 0 as the base each fail one unit case. P1
  misses (b) and (c), which `formal-verify-progression`'s SKILL.md records.
- `scripts/check.sh`: 4211 passed, 1 xfailed (backfill's own finding).
