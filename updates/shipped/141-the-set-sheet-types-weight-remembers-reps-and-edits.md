# 141 — The set sheet: typed weight, remembered reps, per-set effort, and editing

Status: shipped on branch `gym-opengym-ideas` (a1d69bb), 2026-11-09, verified by the orchestrator (see PLAN.md).
Batch: first live gym session feedback (137–143)
Blocked by: 139 (`calibrating_until`) and 140 (routes)

## Why

The user's first session, 2026-11-09:

1. "let Weight input be direct user number input ... keep plus and minus
   for changing quickly".
2. "Like how it remembers weights from 1st set, do same for reps and add a
   plus minus interface".
3. Per-set effort, independent per set (140 stores it).
4. "couldn't edit out an entry i already made", for open **and** finished
   Sessions, the finished one labelled a Correction.

User decision: **one keypad, tap a field** to choose what it types into. The
iOS keyboard never opens over the sheet.

# Implementation spec

## Decisions

- **D1. Two fields, one keypad.** `SetLogSheet` shows a Reps row and a
  Weight row, each `[−] value [+]`. The value is a button with
  `aria-pressed` for "the keypad types here". Reps is selected on open.
  Keypad rows: `7 8 9 / 4 5 6 / 1 2 3 / . 0 ⌫`. `.` is disabled while Reps
  is selected. Typing into a freshly selected field **replaces** its value
  (first key clears, like a calculator); later keys append. Weight allows one
  decimal place (POUNDS is one decimal, scaled ×10, LVTM-0007) and converts
  through `parseAmount`. Never a float in state; keep the text buffer and
  derive the scaled int. − / + step reps by 1 and weight by 2.5 lb, clamped
  at 0. The ramp-in "—" and its cue stay for an unknown weight
  (`loadUnknown`).

- **D2. Seeds.** Weight = `effectiveLoad` (unchanged). Reps = the most
  recent live logged set's reps for this exercise this Session, else
  `rep_hi`. Effort = **none selected**, always. Seeding effort from set 1
  is exactly the dependence the user complained about.

- **D3. Effort in the sheet.** Three buttons (`Failed`, `1-2 left`,
  `3+ left`) as a `role="radiogroup"` labelled "How many reps were left".
  Optional: Log set works with none picked, and tapping the picked one clears
  it. Sent as `rir` with the log.

- **D4. Edit a set.** A done chip is a button (`aria-label="Edit set N:
  R reps at W lb"`). It opens the same sheet in edit mode, prefilled with
  that set's reps, weight and effort, titled "Edit set N". Primary is
  **Save**, disabled until something changed (no false success). Secondary
  is **Remove set**, two-step (first tap reads "Tap again to remove"). Save
  calls `PUT /sets/{id}`; Remove calls `DELETE /sets/{id}`. ⚠️ As built in 140, `PUT /sets/{id}` requires
  **all three** of `reps`, `load`, `rir` (`rir: null` = no effort) and rejects any
  other key with 422; always send the full triple. Removing a set
  never starts the rest timer; logging one still does (130).

- **D5. The finished Session, correctable.** New route
  `/train/sessions/:sessionId` (outside `ShellLayout`, like `/train`). It
  renders that Session's exercises and chips read-only, except that tapping a
  done chip opens D4's sheet with a **Correction** banner: "This session is
  finished. Saving changes the record and re-works your next weights."
  Entry points: `SessionFinished` gets "Review or correct this session", and
  the `/train` preview shows "Last session · <weekday, date>" from
  `GET /sessions?program_id=` (latest finished). Logging a **new** set into a
  finished Session stays impossible: chips with no set are not buttons here.
  That would be a Backfill, which this screen does not offer.

- **D6. Remove what 140 retired.** No per-exercise effort row remains.
  Done chips show a small effort mark when the set has one (`F`, `1-2`,
  `3+` in the mono face, LVTM-0036: every figure in JetBrains Mono).

- **D7. Calibrating label.** When the exercise's progression row says
  `calibrating_until`, the target line reads `3 × 8-10 · calibrating until
  Nov 23`. Uses 139's field; never computed client-side. ⚠️ As built,
  139 also returns `status: 'calibrating'` with `calibrating_until: null`
  (D3: a Session prescribed at 0 outside the window, where a load was
  lifted). Key the label on `status`, not on the date being non-null. That
  case reads `· settling your weight` with no date.

- **D8. The ⓘ sheet is unreadable over the page.** Measured 2026-11-09:
  its content overflows a translucent panel, so the exercise cards behind
  show through the cue text
  (`.verify-runs/evidence/2026-11-10T02-55-08-367Z-prove-137-138/01-info-sheet-open.png`).
  The set sheet is fine. Make the info sheet scroll inside an opaque panel
  like the set sheet, and check it in **both** themes against LVTM-0036's
  rule (each theme solved on its own ground).

## Tests

- MSW e2e (`web/tests/e2e/training*.spec.ts`): typed weight `47.5` logs
  `475`; `.` disabled on Reps; reps seeded from set 1; effort unselected on
  set 2 after picking one on set 1; edit saves `PUT` with only the changed
  values; Save disabled when unchanged; Remove is two-step; the
  finished-session route shows the Correction banner and has no empty-chip
  buttons. Fixtures use the real shapes (142 makes that structural).
- Visual: the sheet at 320px and 390px, light and dark.
- Real server: 142's journeys drive all of this. The ticket is not done
  until they PASS.

## Out of scope

Logging sets into a past Session (Backfill), plate math (132), and
bot-side editing.
