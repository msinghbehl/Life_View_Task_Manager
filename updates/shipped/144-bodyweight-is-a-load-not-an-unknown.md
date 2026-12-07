# 144 — Bodyweight is a load, not an unknown

Status: shipped on branch `gym-opengym-ideas` (b743b81), 2026-11-09, verified by the orchestrator (see PLAN.md).
Batch: first live gym session feedback (137–144)
Blocked by: 141 (same sheet and exercise card)

## Why

The user, 2026-11-09: "for certain exercises I might just be doing at body
weight like the hanging leg raises and standing calf raises."

Load 0 means two things today. Before anything is logged it means
**unknown** (ticket 112's ramp-in: "pick your weight"). After a set is
logged at 0, it means **bodyweight**, but the app still says "pick your
weight". For Standing Calf Raises (equipment `machine` in the library;
there is no body-only calf raise to swap to) it is worse: after 139's
two-week window, a 0 lb exercise whose sets all reach `rep_hi` hits
`needs_increment` and asks for the machine's smallest jump. The user is
not using the machine. Hanging Leg Raise is `body only` and already
progresses by reps; only its label is wrong.

# Implementation spec

## Decisions

- **D1. Bodyweight is a fold, never a stored flag.** A `prescribed_set` is
  **bodyweight** iff its load is 0 and either the exercise's equipment is
  `body only`, or the exercise's most recent finished live Session in this
  Program logged at least one live set and **every** live set at load 0. A
  first-ever 0 with no history stays **unknown**. Computed in `core`, not
  in the client.

- **D2. Bodyweight progresses by reps.** After the calibration window, a
  bodyweight session uses the reps path `progression_rule.py` already has
  for `body only` (`rep_hi + 1`), whatever the equipment class. It never
  returns `needs_increment`. Inside the window, 139's verdict (0) stands.
  Logging any set above 0 later is added weight, and 139's D3 ("never jump
  from a load nobody lifted") settles it. No new rule.

- **D3. The API says which.** `GET /sessions/{id}` and the today preview
  carry `bodyweight: boolean` on each prescribed set, and the progression
  rows carry it too. The TS types gain it. Fixtures follow 142's
  server-shaped JSON once that exists.

- **D4. The screen says which.**
  - The target line reads `3 × 10-15 · bodyweight`, never "pick your
    weight".
  - In the sheet, the weight value at 0 reads `Bodyweight` (bodyweight) or
    `—` with the ramp-in cue (unknown). Typing a weight on a bodyweight
    exercise shows `BW + 10 lb`.
  - The unknown cue gains "Enter 0 for bodyweight".

- **D5. The effort row fits on a small phone.** Measured 2026-11-09 on the
  real server at iPhone SE (375 × 667), dark: the effort buttons sit half
  under the sheet's Cancel / Log set bar
  (`.verify-runs/evidence/141-sheets/dark-se-set-sheet.png`). The
  `@media (max-height: 700px)` rule in `training-sheets.css` already shrinks
  the keys to 42px and is still about one row short. Make every control in
  the sheet, the effort buttons included, fully visible without scrolling at
  iPhone SE and iPhone 13, in both themes. Keep keys at least 40px tall
  (it's used standing up). Proof: a real-server check that each effort
  button's box lies above the action bar's top edge at SE.

## Tests

- D1's rule, each branch: `body only` at 0 with no history → bodyweight; a
  `machine` exercise at 0 with no history → unknown; a `machine` exercise
  whose last session was all 0 → bodyweight; one set above 0 → not
  bodyweight.
- D2: the live calf-raise case (two sets of 20+ reps at 0 lb, after the
  window) gives a reps progression, never `needs_increment`.
- UI (MSW, server-shaped fixtures): the bodyweight label, `BW + 10 lb`, and
  the unknown cue.

**Mutation proof:** (a) "any set at 0" in place of "every set at 0" fails
the mixed-load test; (b) drop the equipment override in D2 and the calf
raise asks for an increment again.

## Out of scope

Logging the user's own body weight to price bodyweight work, and plate math
(132). The user logs plate-loaded machines as **total plates**, the bar
excluded (decided 2026-11-09); nothing in code depends on that yet.
