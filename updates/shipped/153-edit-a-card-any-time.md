# 153 — Edit a Card any time, outside a Session

Status: shipped (awaiting acceptance)
Batch: third gym feedback (152–155), 2026-11-14
Found by: the user, 2026-11-14 ("why isn't our module editable to whenever we
want?")
Blocked by: 152 (shares the exercise picker), 154 (search), 155 (timed holds
show seconds here too).

## Why

There is no page that edits a Card. The Program was seeded by migration 0040,
and the only ways to change it are 150's in-Session `Swap` and Block Review's
apply. The backend already has everything: `core/training/slots.py`
(`create_slot`, `edit_slot`, `delete_slot`, `reorder_slots`) behind
`POST /cards/{id}/slots`, `PATCH /slots/{id}`, `DELETE /slots/{id}`,
`PUT /cards/{id}/slots/order`. The web only ever calls
`editSlotIncrement`. Config belongs in the web UI (LVTM-0009).

# Implementation spec

## Decisions

- **D1. A page, `/train/program`**, linked from `/train` as "Edit cards"
  (a quiet link, not a primary button; `/train` stays the act surface). It
  lists every live Card of the Program in ring order, each with its live
  Slots in position order. Each row: exercise name, then the figures line
  in the mono face, `2 × 8–10 · opens at 45 lb` (bodyweight / pick-your-weight
  render exactly as `SessionPreview` does; seconds for a timed hold, per
  155).
- **D2. Tap a row → an edit Sheet**: exercise (the picker from 150/152,
  extracted into one shared component if not already), sets, rep low, rep
  high, opens-at weight, and Remove. Up/Down buttons on each row reorder
  (no drag). "Add exercise" at the end of each Card opens the same Sheet
  empty.
- **D3. ⚠️ An edit must not quietly reset the weight.** Any prescription
  write re-seeds the Slot (ticket 129 D1), so the next Session opens at
  `slot.load`, which is `0` for every live Card B Slot. A rep-range edit that
  sent only `rep_lo`/`rep_hi` would turn "opens at 45 lb" into "pick your
  weight". So the Sheet's sets, rep low, rep high and opens-at are **all
  prefilled from the next prescription** (the fold can move the range too),
  not from the Slot row, and every save that changes any of them sends all
  four as shown. Changing the exercise clears
  opens-at to blank (= start over, `load 0`) and sends `increment: null`,
  matching 150's swap. Needs one read: `GET /programs/{id}/next` returning
  `next_prescription` for each live Slot of each live Card (or the same
  data folded into `GET /programs/{id}`; pick one, keep `api.py` from
  growing, it is pinned).
- **D4. An open Session is never touched, and an edit beats its result.**
  ⚠️ *Amended 2026-11-14 (orchestrator), after the implementer measured the
  first draft:* Block Review's floor (`_SEED_FLOOR_SQL`) here would let the
  open Session's frozen prescription fold over the edit, silently discarding
  any same-exercise sets/reps/weight edit once that Session finishes (and at
  once, for a Card whose stale Session from another day is still open). That
  reverses ticket 129 D1, which `test_06_an_edit_made_while_a_session_is_open_wins_over_its_result`
  pins. So: page edits use plain `PATCH /slots` with its **default** floor
  (`MAX(session.id)`), unchanged. Slot edits never reach a frozen
  `prescribed_set` (LVTM-0032, already true). While a Session is open the
  page says "A session is open. Changes start with the next one." which is
  then true. Do not move `_SEED_FLOOR_SQL`. Mutation proof: switching page
  edits to Block Review's floor must fail a test.
- **D5. ⚠️ One live Slot per exercise per Card, enforced in core.** Neither
  `create_slot` nor `edit_slot` refuses a second live Slot for the same
  `(card_id, exercise_id)`; progression history is keyed by that pair, so
  two Slots would share one history. Refuse it in both (`ValueError` →
  400, or a conflict → 409 to match 150's `SwapConflict`; be consistent).
  Check the live DB copy has no such duplicate before adding the guard.
- **D6. Remove is a soft delete** (existing `delete_slot`). The Sheet says:
  "Full Body B stops doing Leg Press. Past sessions keep it." Refuse removing
  a Card's last live Slot (a Card with nothing to do). Whole-Card add,
  rename and remove are out of scope.
- **D7. Whitelisted bodies stay whitelisted.** The PATCH route already types
  fields `Any`; any new body follows CLAUDE.md's "a write that changes
  nothing must never answer ok".

## Tests

- pytest: the duplicate-Slot refusal on create and edit; an edit made while
  a Session is open still opens the next Session after that one finishes
  (D4, amended); last-Slot removal refused; the new read route's shape.
  **Mutation proofs**: drop each guard; switch page edits to Block Review's
  floor; make the page send no `load` on a rep-range edit (a web test must
  catch this one).
- Playwright (MSW): the page renders Cards and Slots in order; the edit
  Sheet's opens-at is prefilled from the next prescription; a rep edit sends
  `load`; an exercise change sends `load: 0, increment: null`; reorder sends
  the full order; Remove copy.
- `verify-lifeview`: new journey `train-edit-cards.mjs`: change a rep range
  (the next preview keeps its weight), change an exercise, add, remove, move
  up; assert the DB after each, and that an open Session's
  `prescribed_set` rows did not move. Run the sheet-geometry sizes.
- `formal-verify-progression` (a new write path to Slots).

## Out of scope

- Adding, renaming, removing or reordering whole Cards.
- Editing an open Session's list from this page (152's swap does that).

## Shipped

2026-11-14, on `gym-card-editor`, against the amended D3/D4 (`90bbcbe`).

**What changed.**
- `core/training/slot_rules.py` (new, a leaf): `SlotConflict(ValueError)`, `refuse_second_live_slot` (D5: one live Slot per `(card_id, exercise_id)`; a removed Slot and another Card's Slot do not count, and an edit naming its own exercise is not a second Slot) and `refuse_emptying_card` (D6). `core/training/slots.py` calls them from `create_slot`, `edit_slot` (when `exercise_id` is sent) and `delete_slot`, so Block Review, 150's swap and the seed get the same refusals.
- `core/training/sessions.py`: `program_has_open_session`, any day.
- `api_routes/training_slots.py`: `GET /programs/{id}/next` (each live Card in ring order, each live Slot as the next Session opens it: the preview's Slot shape plus `exercise_name`, and `session_open`). `_previewed_slot_summary` moved here from `training_sessions.py`, which now imports it. A `SlotConflict` is a 409 on `POST /cards/{id}/slots`, `PATCH /slots/{id}` and `DELETE /slots/{id}`. `PATCH /slots` keeps `edit_slot`'s default floor (D4, amended); `_SEED_FLOOR_SQL` did not move. `api.py` did not grow.
- Web: `/train/program` (`CardEditorPage.tsx`), linked from `/train` as a quiet underlined "Edit cards". One panel per Card, each row the exercise and its figures in the mono face (`3 × 8-10 · opens at 30.0 lb`, `· bodyweight`, `— weight TBD`, seconds for a hold; the figures wrap between the range and the weight, never inside either), `↑`/`↓` at 44px, and "Add exercise". `SlotEditSheet.tsx`: exercise (the picker), Sets, Rep low/high (Seconds low/high for a hold), Opens at (lb), Remove with a confirm step (`Full Body B stops doing Leg Press. Past sessions keep it.`); a Card's last exercise has no Remove. `lib/slotForm.ts` holds D3: all four figures prefill from the next prescription and a save that changes any sends all four; a new exercise clears opens-at and sends `increment: null`; Save is disabled when nothing changed. `ExercisePicker.tsx` is the picker extracted from `SwapExerciseSheet.tsx`, which now uses it (its query stays with the sheet, so Back keeps it). `targetLine.ts` gains `previewParts`/`previewLine`, shared with `SessionPreview`.
- `tests/test_api_training_slots.py`, `test_programs.py`, `test_sessions.py`, `test_session_log.py`: fixtures that put one exercise on a Card twice, or removed a Card's only Slot, now use a second exercise or keep a second Slot. `test_open_session_rejects_a_card_whose_only_slot_was_deleted` writes that state directly, since `delete_slot` now refuses it.

**Choices the spec left open.** 409 for both D5 and D6 (state, not request). The read route lives beside the Slot routes. A new Slot starts at 3 × 8-10, or 3 × 30-60 s for a hold, with opens-at blank. `POST /cards/{id}/slots` (Add) keeps `create_slot`'s `MAX(session.id)` seed, unchanged.

**Live copy** (`.backup` read-only of the live DB, scratch only; scripts refuse `LifeView/data` and `*lifeview.db`). No duplicate live `(card_id, exercise_id)` Slot, no open Session. Card B's Dumbbell Bicep Curl through `edit_slot` as the page sends it (`target_sets 2, rep_lo 10, rep_hi 12, load 250`, the next prescription's load): before `2x12-15 @250`, after `2x10-12 @250`; the other eight Card B rows identical. The same edit sending only the range opens at `@0`, the reset D3 prevents.

**Runs.** `pytest -q` 4412 passed, 1 xfailed (the known backfill-peaks finding). `ruff check .` clean. `formal-verify-progression` 5 passed (`tests/formal` 5 passed, 1 xfailed). `tsc -b` clean; `oxlint` the one pre-existing warning (`ui/Sheet.tsx`). Full Playwright (chromium, mobile, firefox, webkit) 1174 passed, 4 skipped (already skipped), including the new `training-card-editor.spec.ts` (17 tests) and `training-card-editor.visual.spec.ts` (8 new baselines: page and sheet, light and dark, 320 and 390); no existing baseline changed. `privacy_scan.py --upstream main` clean. Journeys, each on a fresh instance: `train-edit-cards` (new; honours `LV_DEVICE`/`LV_SCHEME`) PASS on iPhone 13 light and iPhone SE dark; `train-swap`, `train-timed-hold` PASS on both; `train-sheet-geometry` PASS at all four sizes in both themes.

**Mutation proof** (exact edit, file checked changed, run, original bytes written back; every web mutant type-checks):

| Mutant | Red tests |
| --- | --- |
| `create_slot` drops the second-Slot refusal | `test_create_refuses_an_exercise_the_card_already_has`, `test_a_second_slot_of_one_exercise_on_create` |
| `edit_slot` drops it | `test_edit_refuses_an_exercise_another_slot_on_the_card_has`, `test_a_second_slot_of_one_exercise_on_edit` |
| `delete_slot` drops the last-Slot refusal | `test_removing_the_last_live_slot_is_refused`, `test_another_cards_slots_do_not_count`, `test_removing_a_cards_last_slot` |
| Over: the refusal counts the Slot being edited | `test_edit_naming_its_own_exercise_is_not_a_second_slot` |
| Over: it counts removed Slots | `test_create_allows_it_once_the_old_slot_is_removed` |
| Over: it ignores the Card | `test_create_allows_it_on_another_card`, 150's `test_another_cards_exercise_is_allowed`, `test_history_is_per_card`, `test_an_abandoned_session_on_one_day_does_not_move_a_multi_card_ring` |
| Over: refuse removing with two live Slots | 10, incl. `test_removing_one_of_two_is_a_soft_delete`, `test_delete_slot_is_soft`, `test_a_removed_slot_is_not_listed` |
| `PATCH /slots` uses Block Review's floor | `test_the_next_session_after_it_opens_at_the_edit` |
| A `SlotConflict` answers 400 | `test_a_second_slot_of_one_exercise_on_create` |
| `/next` reads the Slot's stored values | `test_each_slot_reads_where_the_next_session_opens` |
| `/next` never says a Session is open | `test_it_says_when_a_session_is_open` |
| `program_has_open_session` ignores the Program | `test_another_programs_session_does_not_count` |
| Web: a rep-range edit sends no `load` | `a rep-range edit sends all four, the weight as shown`, `a weight edit sends the typed pounds…` |
| Web: an exercise change keeps the weight | `an exercise change starts over: load 0, increment null` |
| Web: an exercise change sends no `increment` | same |
| Web: opens-at not prefilled from the next prescription | `prefills every figure…`, `a rep-range edit sends all four…` |
| Web: reorder sends only the moved pair | `Up and Down send the whole order` |
| Web: Remove without its confirm step | `says what it does, then soft-deletes` |
| Web: Remove offered on a Card's last Slot | `a Card's last exercise has no Remove` |
| Web: the sheet's picker offers what the Card does | `picks from what the Card does not already do…`, `an exercise change starts over…` |
| Web: the shared picker ignores `hidden` | the two above and the swap's `the picker hides what the card already does and what the gym lacks` |
| Web: no open-session banner | `an open session is named, and the page still edits` |
| Web: a hold's labels say Rep | `a hold counts seconds`, `a hold starts at seconds` |
| Web: Save enabled with nothing changed | `prefills every figure…` |
| Web: rows drop the weight phrase | 4, incl. `renders every Card and its Slots in order…` |
| Web: no "Edit cards" link on `/train` | `/train links to the editor quietly` |

A first shared-picker mutant (`hidden.size < 0 || …`) was logically a no-op and passed; it was redone as `hidden.size >= 0 || …`.
