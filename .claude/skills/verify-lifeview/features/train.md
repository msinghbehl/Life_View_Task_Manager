# Train

`/train` is the gym: the Program's next Card previewed, then a live Session where each exercise carries a target line and tappable set chips, and a bottom sheet logs, edits and removes sets. A finished Session reopens at `/train/sessions/:id`, where a tap corrects a set and an empty chip adds one you missed. It sits outside the three-slot bottom bar (LVTM-0020), like `/inbox`. The server folds the next weights from the log (LVTM-0033), so what a journey proves is the UI reading the real response shapes, which the MSW suite cannot.

## Sub-features

- `entry` is a link named `Train` (the arrow is `aria-hidden`, so match `/^Train/`, never `"Train →"`) on the Area page of the Program's Area, next to `Block review`, and on Today's Gym Habit row, due or not (`TodayHabitRow.tsx` gates only on a linked Program). Both render only for a live, active Program, so a fresh DB shows neither.
- `preview` is `/train` with no open Session: a `Next up` heading, the Card's name, one row per Slot (`3 × 8-10 @ 35.0 lb`, `3 × 10-15 · bodyweight`, or `3 × 12-15 — weight TBD`), `button "Start session"` (a `POST /sessions`, nothing is written until the tap), and, once a finished Session exists, `link "Last session · <weekday, date>"`.
- `session` is one `li.training-exercise` per exercise with a target line `.training-exercise__target`, a chip row `list "Sets for <name>"`, a `Warm up` line (compound, load above 0, any equipment except `body only` and `bands`) that disappears once the exercise has a logged set, `ⓘ` and `⊘`, and a sticky top bar with `N of M sets` and, after each logged set, the rest timer (`Rest 1:25`, `+30 s`). `Finish` closes the list; with sets unlogged its first tap only asks `Finish with N sets not logged? Tap again`. After Finish a `Session logged` screen offers `Back to Today` and the review link.
- `target-line` reads `3 × 8-10 · calibrating until Nov 23` while an exercise is inside its two-week window (139), `· settling your weight` with no date in the 0-lb case, `· bodyweight` or `@ BW + 10.0 lb` (144), and `— pick your weight` for an unknown 0.
- `set-sheet` is `dialog` "Log a set — <name>": a Reps row and a Weight row, each `[−] value [+]` with the value a button (`aria-pressed` says the keypad types into it), one keypad `7 8 9 / 4 5 6 / 1 2 3 / . 0 ⌫`, `radiogroup` "How many reps were left" (`Failed`, `1-2 left`, `3+ left`), `Cancel` and `Log set`. Reps seeds from the previous set, weight from `effectiveLoad`, effort is never seeded (141).
- `edit-set` is a done chip `Edit set N: R reps at W lb` (N is the position on screen, not `set_no`). The same sheet's accessible name is `Edit set N — <exercise>` (its heading reads `Edit set N`), with `Save` (disabled until something changed) and a two-step `Remove set` / `Tap again to remove`. Save is `PUT /sets/<id>` with the full triple; Remove is `DELETE /sets/<id>`.
- `finished` is `/train/sessions/<id>`: chips for logged sets are buttons, empty chips are `button "Add set N"` (a Backfill, ticket 149; a set added after finishing shows `, added later` in its name and a `+` on the chip). Reached from `link "Review or correct this session"` after Finish, or from `Last session ·` on the preview. The sheet opens with the Correction banner `This session is finished. Saving changes the record and re-works your next weights.`
- `info-sheet` is `button "Form cues for <name>"` opening a `dialog` with the name, cues, frames, `Primary muscles` and `Secondary muscles`, and a demo link or a disabled `No demo linked`.
- `increment-prompt` appears under an exercise whose verdict is `needs_increment` (past its window, equipment with no known jump): `textbox "Smallest increment for <name>, in pounds"` and `Save`, a `PATCH /slots/<id>` writing `slot.increment`.
- `unavailable` is `⊘`, named `Mark <name> not available at my gym` (then `<name> is marked unavailable at my gym -- tap to bring it back`, `aria-pressed`), with a `status` note. The Area page lists flagged exercises under `Not at my gym` with `Bring <name> back`. **No journey drives it.**
- `coverage` is the Area page's Coverage panel (`radiogroup "Coverage window"` `7d`/`30d`, per-muscle badges, `swap?`), shown only for an Area with a live, active Program. **No journey drives it.**
- `block-review` is `/block-review?program_id=` (`Block review →` on the Area page). **No journey drives it**, and its generate step needs OpenRouter, so it stays unverifiable here.

## How to get to it (user POV)

- `Areas` in the bottom bar, then `Fitness`, then `Train →`. Or `Today`, on a day the Gym Habit is due, then its row's `Train →`.
- `/train?program_id=1` is the entry route a journey may `goto`; `/train/sessions/<id>` is reached by link.

## Driving it with pw.mjs

Preconditions: `seedGym(seed, db)` from `scripts/train.mjs` does the baseline, `seed('habits.py','add','Gym','--area','Fitness','--weekdays','mon,wed,fri')`, `seed('exercises.py','import','data/exercises.json')`, `seed('seed_program.py')` (Program 1, "Full Body": Cards A, B, C of nine exercises each, every Slot at load 0). Past Sessions come from `scripts/training.py`: `open --date`, `log <session> "<exercise>" <reps> <lb> [--rir]`, `finish <session> --date`; `seedFinishedRound` wraps them. Seeding is a precondition only, never the action under test.

- **Log and edit.** `train-log-and-edit.mjs`: Area page to `Train →`, `Start session`, chip `1`, type on the keypad, pick an effort, `Log set`. DB: `logged_set` rows carry per-set `rir`; an edit voids the old row and inserts a replacement at the same `set_no` with `replaces_id`; a removal only sets `voided_at`.
- **Finish guard.** `train-finish-guard.mjs`: log one set, the rest timer shows in the sticky `.training-bar` (no Finish in it), scroll to `Finish` with the bar still at the top, tap once (`finished_at` stays NULL, the label asks `Finish with N sets not logged? Tap again`), tap again (`finished_at` set).
- **Info sheet.** `train-info-sheet.mjs` opens the `ⓘ` on all nine exercises. Run it as `LV_SCHEME=dark` and `LV_DEVICE='Desktop Chrome'` too.
- **Increment.** `train-increment-prompt.mjs` seeds Goblet Squat lifted 20 days ago, so today is past the window, then logs three sets at `rep_hi`. DB: `slot.increment = 50`.
- **Calibration.** `train-calibration.mjs` seeds a finished round 3 days ago with in-range, above-range and below-range lifts and reads the target lines and `prescribed_set.load`.
- **Add a set you missed to a finished Session.** `train-backfill.mjs` goes preview, `Last session ·`, `Add set 2` and `Add set 3` (the Backfill banner), reads the `logged_at` stamps and the new preview weight.
- **Correct a finished Session.** `train-correct-finished.mjs` goes preview, `Last session ·`, edit set 1, `Back`, and reads the new preview weight.
- **Bodyweight.** `train-bodyweight.mjs`. **Sheet geometry.** `train-sheet-geometry.mjs` measures the set sheet at 320 × 568, 375 × 667, 390 × 844 and 390 × 664 in both themes.
- **Run them on fresh instances** with `scripts/run-journeys`, which brings one up and takes it down per journey.

## Gotchas

- **Each Train journey needs a fresh `up`.** `seed_program.py` is idempotent, but sessions accumulate: `train-log-and-edit` and `train-bodyweight` call `requireNoSessions` and fail with "run lv-verify down, then up" rather than assert against someone else's rows. `train-info-sheet`, `train-increment-prompt` and `train-sheet-geometry` tolerate an open Session. Never run two Train journeys on one instance by hand; `run-journeys` does not.
- **A finished round needs three Sessions.** The ring is `cards[finished % 3]`, so after one finished Session the preview is Card B. `seedFinishedRound` finishes A, then B and C with earlier dates, so today previews A again and `Last session ·` (newest by `occurred_on`) is A.
- **`needs_increment` is unreachable on day one.** Since 139 an exercise inside its 14-day window settles a weight and never asks for a jump, so the prompt needs a Session finished 14 or more days ago.
- **Playwright's devices are not the sizes their names suggest.** `iPhone SE` is 320 × 568 (not 375 × 667) and `iPhone 13` is 390 × 664 (the 844 includes browser chrome), so the geometry journey sets and reads back its viewport.
- **The finished-session edit sheet scrolls about 64px at 320 × 568** (found by 144). That is a known shortfall, recorded here and not passed; `train-sheet-geometry` measures the log sheet only.
- **Chips are labelled by position on screen**, not `set_no`: after removing set 2, the old set 3 reads `Edit set 2`. The field toggles are exactly `Reps` and `Weight`, so use `exact: true`, scoped to the `dialog`.
- **Every `step()` runs the control-size probe** (`scripts/probe.mjs`): a visible input, textarea, select or button laid out under 24 × 24 CSS px is a problem and fails the journey with its name and size. That is ticket 138's 22px input made structural. It has no allow-list, so a disabled or intentionally tiny control fails too.
- **Server-shaped fixtures.** The MSW fixtures for `/train` spread `web/tests/e2e/fixtures/training/*.json`, and `tests/test_web_training_fixture_shapes.py` holds those equal to the real routes' shapes. Add a key to a response, and that test names the missing path.
- `/block-review`'s generate calls OpenRouter and is out of scope; Telegram is too.
