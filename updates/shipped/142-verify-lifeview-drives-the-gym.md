# 142 — verify-lifeview drives the gym module

Status: shipped on branch `gym-opengym-ideas`, 2026-11-09, verified by the orchestrator (see PLAN.md).
Batch: first live gym session feedback (137–143)
Blocked by: 141 (journeys drive its UI). D3 and D4 can land first.
Method: pstack `create-verification-skill` §3–4 (extend the map) and
`maintain-verification-skill` (prove every feature live);
`principle-encode-lessons-in-structure` for D3 and D4.

## Why

The user's first real session found two crashes-in-practice that ~120
green MSW specs never saw: the ⓘ sheet blanked the app (137) and the
increment input was 22px wide (138). `verify-lifeview`'s map says
`Train (/train, /block-review)` is **"Not yet mapped"**: nothing has ever
driven the gym module against the real server. One exploratory drive found
both bugs in minutes.

# Implementation spec

## Decisions

- **D1. A seed lever for training state.** New `scripts/training.py` (same
  `_common.py` conventions, `--db`, `--date`): `open` (the next Card for a
  Program on a date), `log <session> <exercise name> <reps> <load>
  [--rir]`, and `finish <session>`. It calls `core` only. Journeys need past
  finished Sessions (calibration, finished-session corrections), and the app
  reads the wall clock. Seeding is preconditions only; the action under test
  always goes through the UI.

- **D2. `features/train.md`**, per the map's entry contract (four H2s),
  plus the README index entry, replacing "Not yet mapped: Train". Baseline
  precondition documented: `seed('habits.py','add','Gym',...)`,
  `seed('exercises.py','import','data/exercises.json')`,
  `seed('seed_program.py')`. `seed_program` refuses a second Program, so the
  Train journeys need a fresh `up`; say so in Gotchas.

- **D3. A control-size probe in `scripts/pw.mjs`'s `step()`.** Every
  visible `input`, `textarea`, `select` and `button` must render at least
  24 × 24 CSS px. A smaller one is recorded as a **problem**, which fails
  the journey and names the control's accessible name and size. This is
  138's lesson, encoded. **Proof:** revert 138's `btn--inline`, and the
  increment journey FAILs naming the 22px input; restore. Run every
  existing journey once afterwards to show the probe raises no false
  positives on the rest of the app. Hidden or off-screen-by-design controls
  are excluded by visibility, not by an allow-list.

- **D4. Fixtures shaped by the server.** Move the training MSW fixtures'
  **base payloads** (exercise detail, session detail, today preview,
  progression) into `web/tests/e2e/fixtures/training/*.json`. The TS
  fixtures import them and apply per-test overrides. New pytest
  `tests/test_web_training_fixture_shapes.py` seeds a DB through `core`,
  calls the real routes with the FastAPI test client, reduces both the
  response and the fixture to a **structural shape** (keys, and the JSON type
  of each value, recursively, an array as its element shape), and fails on
  any difference, naming the path (`muscles: object vs array`). **Proof:**
  put `muscles` back to the array shape in the fixture JSON and the test
  fails naming `muscles`; restore.

- **D5. Journeys** (all at iPhone 13; the sheet journey also dark and
  `Desktop Chrome`):
  - `train-log-and-edit.mjs`. Start the session; log set 1 with typed
    weight and effort `3+ left`; open set 2 and assert the effort is
    unselected and reps are seeded from set 1; log it at `1-2 left`; edit
    set 1's weight; remove set 2. DB proof: `logged_set` rows carry per-set
    `rir`, the edited row is voided with a replacement holding the same
    `set_no` and `replaces_id`, and the removed set has `voided_at`.
  - `train-info-sheet.mjs`. ⓘ on every exercise of the open Session opens a
    dialog with its name; zero page errors. Screenshot one, both themes.
  - `train-increment-prompt.mjs`. 137/138's proof, kept: the input is
    ≥ 120px wide, and Save writes `slot.increment`.
  - `train-calibration.mjs`. Seed a finished session 3 days ago with
    the 2026-11-09 live sets for three exercises (in range, above range,
    below range); open today's Session in the UI; the target lines show
    139's D2 loads and "calibrating until". DB proof: `prescribed_set.load`.
  - `train-correct-finished.mjs`. Seed a finished session; reach it from
    the `/train` preview's "Last session" link; correct one set; see the
    Correction banner; DB proof as above; the next preview's weight
    reflects the corrected set.

- **D5b. Adopt 141's drive.** `.verify-runs/scratch/141-set-sheet.mjs`
  and `141-sheets.mjs` (gitignored) proved 141 but **did not seed their own
  preconditions**. On a fresh `up` the first failed with "Start session not
  found" until the orchestrator seeded by hand. Every journey seeds itself
  with `seed()`. Use 141's handles: the field toggles are exactly "Reps" and
  "Weight" (use `exact: true`, scoped to the `dialog`), chips are `Edit set N:
  …` where N is the **on-screen position**, not `set_no` (gaps remain after
  a removal), and empty chips in a finished session are `role="img"`.
- **D5c. Adopt 144's drive** (`.verify-runs/scratch/144-bodyweight.mjs`, which
  seeds itself): bodyweight labels, `BW + 10 lb`, and the effort-row geometry
  check. ⚠️ Playwright's `iPhone SE` device is **320 × 568**, not 375 × 667.
  Keep the geometry assertion for the log sheet at 320 × 568, 375 × 667 and
  390 × 844 in both themes. The finished-session edit sheet is known to scroll
  ~64px at 320 × 568; record that in the feature's Gotchas, not as a pass.
- **D6. Run it all, then maintain.** Execute every journey, the old ones
  included (D3 touches all of them), and record PASS dates in the README
  like the other entries. Then run `maintain-verification-skill`'s pass over
  the whole map, and report its outcome (clean / changed / blocked) in this
  ticket.

## Out of scope

`/block-review`'s generate, which needs OpenRouter (the skill already marks
it unverifiable). Telegram.

## Outcome (2026-11-09, implementer's notes)

- **maintain-verification-skill: changed.** Index fixed (Train mapped, `/block-review` stays unmapped). Source wave ran one reader per feature file; doc drift corrected in `today-habits`, `area-page`, `create-entity`, `growth` and `train` (period groups, dialog and toggle accessible names, the `Train` link name, the frozen row's missing ring, the Allowance locator that matches two elements, the Growth section order and the clamped `since`). Corrections were checked against source, not re-driven live.
- **D3 proof:** with `btn--inline` removed, `train-increment-prompt` FAILs with `input[text] "Smallest increment for Goblet Squat, in pounds" lays out 22x41px` (evidence `.verify-runs/evidence/2026-11-10T04-40-18-230Z-train-increment-prompt`).
- **D4 proof:** `muscles` as an array in `exercise-detail.json` fails `tests/test_web_training_fixture_shapes.py` with `muscles: object vs array`.
- **The probe found real controls under 24px** (`Back`, `History`, `Pin <Area>`, `What caused this?`, the disabled `No demo linked`), listed in `features/README.md`. Those journeys FAIL on the probe alone until the app is fixed.
