# 176 — Cardio logging: cardio Slots on a Card, the Bout sheet, standalone Bouts

Status: ready-for-agent
Batch: cardio, slice 2 of [164](../backlog/164-design-cardio-is-part-of-training.md).
Builds on [175](175-cardio-schema.md) (tables and core writers). Decisions:
[LVTM-0043](../../docs/adr/0043-cardio-is-a-bout-folded-like-a-set.md).

## Why

175 stored cardio, but only Python can write it. This slice puts it on the
surfaces where you train: you add a cardio Slot to a Card, log a Bout inside
a Session from your watch's numbers, log a standalone run or ride, and see
and correct Bouts on a finished Session. Folds stay in slice 3, so nothing
here progresses a range, earns a Gain or counts toward Coverage yet.

# Implementation spec

## Decided 2026-12-07 (orchestrator, under the user's standing go-ahead)

- **D0. Distance displays in miles, as a code constant.** Loads are already
  pounds with no setting. A display setting would need a settings table that
  nothing else wants yet. One constant (`DISTANCE_UNIT = 'mi'`) sits next to
  the web's formatters. Entry takes miles to 2 decimals and stores metres
  (LVTM-0007, integers). Display rounds to 2 decimals. This closes 164's
  "km / mi" question; revisit it if the user asks for km.
- **D0b. Duration is entered as minutes and seconds, and stored as
  `duration_s`.**

## Decisions

- **D1. API.** New routers live in their own files (`api_routes/training_cardio_slots.py`,
  `api_routes/training_bouts.py`). Each one is thin over the 175 writers:
  - `GET /training/exercises?kind=cardio` adds a `kind` param to the existing
    route. Its default stays strength.
  - `POST /training/exercises/cardio {name, equipment}` → `add_cardio_exercise`.
  - Cardio Slots: create/edit/delete/reorder under a Card, mirroring the
    strength Slot routes' shapes and error codes.
  - Bouts: log (Session-bound), log standalone `{exercise_id, performed_on,
    duration_s, zone, distance_m?, avg_hr?}`, void, correct, backfill.
  - Session detail (`session_detail` and its route) gains `bouts`. That is
    each `prescribed_bout` with its live Bouts. A finished Session's detail
    shows them too.
  - `GET /training/bouts?since=` returns standalone Bouts for the Train page's
    recent list.
  - Errors are 400/404 with the core message. A write that changes nothing is
    refused.
- **D2. Card editor.** It gets an **Add cardio** action that opens the
  ExercisePicker with `kind=cardio`, plus an **Add your own** row (name +
  equipment) that calls the add-cardio route. Cardio Slots render after the
  strength Slots. A `CardioSlotEditSheet` edits the minutes range, Zone (1–5
  segmented), increment (blank = default 5, 0 = interval) and notes. Removing
  the last strength Slot of a Card that has cardio shows the core refusal
  (175 D5 amended).
- **D3. Open Session.** Cardio blocks render after the strength blocks. Each
  shows the prescription, `Zone 2 · 25–35 min`, then the Slot's notes, then
  its logged Bouts. A `BoutLogSheet` collects:
  - duration `mm:ss` (required),
  - Zone (required, 1–5, defaulting to the prescribed Zone),
  - distance in mi (optional),
  - avg HR (optional).
  Every figure is in JetBrains Mono with tabular numerals (LVTM-0036). A Bout
  never has an RIR or effort control. Finish Session behaves exactly as it
  does today. 175 D8 holds: no Bout moves a Habit.
- **D4. Finished Session page.** Lists Bouts under their prescriptions, with
  the same correct / void affordances sets have (reuse `EditSetSheet`'s
  pattern; do not branch inside it). A backfill adds a Bout to a finished
  Session.
- **D5. Standalone Bouts.** The Train page gets a **Log cardio** entry,
  secondary and below the Session controls. It opens a sheet with a cardio
  Exercise picker, a date (today by default, any past date allowed, future
  refused by core), and the Bout fields. Under it is a short **Recent cardio**
  list (last 14 days) with void and correct.
- **D6. Session preview.** The next-Session preview lists the Card's cardio
  Slots after its strength Slots, in the same wording as D3.
- **D7. Visual language.** Dusk glass, light-first. Mobile-first. Use the
  existing training sheet CSS. Files stay under 300 lines; split components
  rather than growing `OpenSession.tsx` or `CardEditorPage.tsx` past their
  pins.

## Tests

- **pytest.** Every route, including the refusals (strength Exercise in a
  cardio Slot, future standalone date, zero duration). Session detail
  includes Bouts. `test_web_api_contract` picks up the new calls.
- **Playwright** (`page.route` mocks):
  - Card editor adds a cardio Slot.
  - The Bout sheet logs and shows a Bout.
  - Standalone sheet.
  - Finished Session correct and void.
  - Visual specs at the standard sizes, both themes, for:
    - the Card editor with cardio,
    - an open Session with a cardio block,
    - the Bout sheet,
    - the standalone sheet.
- **`verify-lifeview` journey `train-cardio.mjs`.** It must honour `LV_DEVICE`
  and `LV_SCHEME`, and verify-all runs it on both devices. Against a scratch
  instance it:
  1. seeds a cardio Exercise through the API,
  2. adds a cardio Slot in the Card editor UI,
  3. opens a Session and logs a Bout through the sheet,
  4. logs a standalone Bout,
  5. asserts the `bout` rows in the scratch DB (duration, Zone, metres),
  6. asserts `habit_completion` is unchanged by the standalone Bout.

**Mutation proofs:**
1. The standalone route drops `performed_on` validation and passes the
   client's date unchecked, if core does not already refuse a future date.
   Otherwise, the miles→metres conversion is off by ×1000.
2. Session detail omits Bouts.
3. The Bout sheet sends the prescribed Zone instead of the picked one.

Gate: `scripts/verify-all` green; cite the `.verify-runs/` file.

## Out of scope

Folds: next range, Gain, Stall, Coverage, Completeness (slice 3). Change set
lines (slice 4). Apple Health (slice 5). Bot capture of Bouts. A km setting.
Interleaving cardio among strength Slots.

## Comments

**2026-12-07 — accepted by the orchestrator at `19486af`.** Implementer's
`verify-all` PASS 54 steps, `train-cardio` on both devices
(`.verify-runs/verify-all-2026-12-07T15-31-32Z.txt`; its check step ran
pytest 5200 passed / 19 skipped and Playwright 1507 passed). Re-verified:
mutant "Session detail omits Bouts" re-run by hand (3 red), restored.
Snapshots read: open Session with a cardio block (light 390), Bout sheet
(dark 320).

Departures accepted: routes follow the codebase's unprefixed paths; `bouts`
joins Session detail at the route, not in core `session_detail` (it feeds
Completeness); routers included via existing routers (api.py pin); the UI
hides Remove on a Card's last strength Slot; card-editor snapshots
regenerated; a Card's count includes cardio Slots.

**Follow-up, carried into slice 3 (177):** a standalone Bout row reads
"Sat, Nov 7 · 20:00 · …", where `20:00` reads as a clock time. Say
"20 min" (or `20:00 min`) wherever a duration follows a date.
