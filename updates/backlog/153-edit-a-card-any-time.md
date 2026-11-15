# 153 — Edit a Card any time, outside a Session

Status: backlog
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
