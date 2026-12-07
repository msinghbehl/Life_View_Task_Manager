# 152 — Swap an exercise you already logged, or just for this session

Status: shipped (awaiting acceptance)
Batch: third gym feedback (152–155), 2026-11-14
Found by: the user, 2026-11-14 ("why can't i swap again? why isn't our module
editable to whenever we want?")

## Why

Live session 2 (Card B, finished) logged two sets of chin-ups under
**Pullups** (387). The user wants them to read **Chin-Up** (109), and Card B to
do Chin-Up from now on. Ticket 150's swap refuses: `slot_swap.swap_exercise`
raises `SwapConflict` for any prescribed set with a live logged set ("a swap
would re-label lifted sets as another exercise"), and the web hides `Swap` on
any block with a live set.

That refusal was over-cautious, not a domain rule. Relabelling what was
lifted is a **Correction** (LVTM-0025, *the past was different*), and the
system already allows Corrections on finished Sessions (`correct_set`, 140).
There is a second real case the swap cannot express either: *the machine was
taken, so today only I did X* (the user did Dumbbell Bench Press because they
could not find Incline). Today every swap changes the Card for good.

# Implementation spec

## Decisions

- **D1. `Swap` on every exercise block**, logged sets or not, in an open
  Session and on `/train/sessions/:id`. Drop the "no live sets" gate in
  `ExerciseBlock`/`FinishedSessionPage` and the `lifted` refusal in
  `swap_exercise`.
- **D2. Two scopes, picked in the sheet, required on the wire.** The confirm
  sheet gets a two-option choice (radio pair, not a checkbox), default
  **From now on**:
  - **From now on** (`for_good: true`): ticket 150's behaviour exactly. The
    Card's Slot becomes the new exercise (`load 0`, `increment NULL`,
    re-seeded at `session_id - 1`), and this Session's prescribed set too.
    Keeps 150's refusal: the Card already has a live Slot for the new
    exercise (409).
  - **Just this session** (`for_good: false`): only this Session's
    `prescribed_set` changes (`exercise_id` = new, `load = 0`). The Slot is
    untouched, so the Card still does the old exercise next time. Refused
    (409) when this Session already has a prescribed set for the new
    exercise: two blocks of one exercise in one Session would merge their
    history.
  `POST /sessions/{id}/swap` takes `for_good`, typed `Any`; anything but a
  JSON bool is a 400 (a missing `for_good` is a 400 too: never default a
  scope the user did not pick). Update the one existing web caller.
- **D3. Logged sets move with the exercise, unchanged.** `logged_set` hangs
  off `prescribed_set`, so no `logged_set` row is written: reps, load, effort
  and `logged_at` all stay. The sheet says so before confirming, listing
  them: "Your 2 logged sets (bodyweight × 4, bodyweight × 3) move to
  Chin-Up." With no logged sets, that line is absent.
- **D4. Effect copy names the scope in full** (150's copy is the template):
  - From now on: "From now on Full Body B does Chin-Up instead of Pullups.
    This session's slot becomes Chin-Up too. Its weight starts over at what
    you lift."
  - Just this session: "This session's Pullups becomes Chin-Up. Full Body B
    still does Pullups next time."
- **D5. Correction tag and hook.** On a finished Session the sheet carries
  the `Correction` tag (as 150) and the write routes `on_correction`, in
  both scopes. An open Session routes nothing (150's rule, unchanged).
- **D6. One transaction** for every write in one swap (150 D2 already
  does this; keep the test).
- **D7. Progression fold, stated.** History is keyed per `(card_id,
  exercise_id)`, so a for-good swap of a lifted block makes those sets the
  new Slot's history (`seed_floor = session_id - 1` keeps them); a
  just-this-session swap takes them out of the old Slot's history, and the
  old Slot's next prescription reads its previous Session. Both are what the
  user said happened. Run the `formal-verify-progression` skill: it lists
  "anything touching prescription" as in scope.

## Tests

- pytest (`tests/test_152_swap_logged.py`, plus updating 150's tests that
  assert the lifted refusal):
  - A lifted block swaps for good: the Slot and the prescribed set change,
    and the logged sets keep every column (snapshot them before and after).
    The next prescription for the new Slot reads those sets.
  - Just this session: the Slot row is byte-identical before and after; the
    prescribed set changes; the next prescription for the old Slot reads the
    previous Session, not this one.
  - Refusals: the Card already has it (for good), the Session already has it
    (just this session), and `for_good` missing / `1` / `"true"` → 400.
  - `on_correction` for a finished Session in both scopes, never for an open
    one (spy on the module it is **called from**).
  - **Mutation proofs** (CLAUDE.md "a test that cannot fail"): put the
    `lifted` refusal back; make just-this-session also edit the Slot; make
    for-good skip the Slot; default a missing `for_good` to true. Each must
    turn a test red.
- Playwright (MSW): Swap shows on a logged block; the sets line lists the
  sets; the scope choice changes the effect copy; the request carries
  `for_good`.
- `verify-lifeview`: extend `train-swap.mjs`: swap a **logged** block on a
  finished Session for good (Correction tag, sets now under the new name),
  and swap just-this-session in an open Session (DB: Slot unchanged).
- **Live-copy proof (scratch `.backup` copy only):** swap session 2's
  Pullups → Chin-Up for good. Expect the two logged sets under Chin-Up, Card B
  Slot 15 = Chin-Up, and Card B's next prescription unchanged elsewhere.

## Out of scope

- Editing a Card outside a Session (153).
- Moving individual sets between exercises.

## Shipped

2026-11-14. `core/training/slot_swap.py` `swap_exercise(..., *, for_good,
today)` drops the `lifted` refusal and takes a required `for_good` bool (a
missing or non-bool one is a `ValueError`, never a default). For good is 150's
write unchanged; just this session runs the `prescribed_set` UPDATE alone and
returns `None` instead of a Slot id. `on_correction` routes for a finished
Session in both scopes. `POST /sessions/{id}/swap` takes `for_good: Any =
None`, so a missing scope reaches the same 400 as `1` or `"true"`, and answers
`slot_id: null` for just this session. No `logged_set` row is written in
either scope (D3).

Web: `Swap` on every exercise block, open or finished. The confirm step has a
`radiogroup "How long"` (`From now on`, the default, and `Just this session`,
the existing `SegmentedControl`), the D4 copy for each, and on a logged block
`Your 2 logged sets (bodyweight × 4, bodyweight × 3) move to Chin-Up.` The
finished page's hint now reads "Swap an exercise to say you did another one."

**One refusal the spec did not list.** "This Session already has the new
exercise" refuses in **both** scopes, not only just this session. Without it,
a just-this-session swap of Press to Row followed by a for-good swap of Curl
to Row passes 150's Card check (the Card has no Row) and leaves two Row blocks
in one Session, the merge D2 names. `test_for_good_when_only_the_session_has_it`
covers it.

**Open edge, unchanged.** After a just-this-session swap, a for-good swap of
that same block refuses with 150's "0 live Slots on this Card do Row": no Slot
backs it. Swapping it back, then for good from the original, works.

**Live copy** (`.backup` read-only, schema already at 43, `swap_exercise(2,
ps 15, 387 -> 109, for_good=True)`): logged sets 21 (voided), 22 (4 reps, 0,
rir 1) and 23 (3 reps, 0, rir 1) read Chin-Up with every column unchanged;
Card B Slot 15 is Chin-Up, `seeded_after_session_id` 1, next `2x6-10 @0
calibrating` (was Pullups, same); Card B's other eight Slots and every Card
A/C Slot and next prescription identical before and after.

**Runs.** `pytest -q` 4365 passed, 1 xfailed (the known backfill-peaks
finding); `ruff check .` clean; `formal-verify-progression`
(`tests/formal/test_progression_properties.py`) 5 passed; `tsc -b` clean;
`oxlint` one pre-existing warning (`ui/Sheet.tsx`); full Playwright 1071
passed, 4 skipped. `training-set-sheet.spec.ts` counted every button in the
Bench block and now counts the chip list, since the block gained `Swap`.
Journeys PASS on a fresh instance each: `train-swap` (extended: a lifted
Goblet Squat swapped for good on a finished Session, a just-this-session swap
on an open one with Card A's Slot unchanged, every `logged_set` cell diffed),
`train-backfill`, `train-correct-finished` (both now take `LV_DEVICE`/
`LV_SCHEME`), each on iPhone 13 light and iPhone SE dark, and
`train-sheet-geometry` (four sizes, both themes).

**Mutation proof** (exact edit, file checked changed, run, original written
back):

| Mutant | Red tests |
| --- | --- |
| Put the `lifted` refusal back | 19, incl. both `test_the_slot_and_prescribed_set_change_and_the_sets_keep_every_column`, `test_only_the_prescribed_set_changes`, `test_a_backfilled_set_moves_too`, `test_a_lifted_block_swaps_for_good`, `test_a_lifted_block_swaps_just_this_session` |
| Just this session also edits the Slot | 7, incl. both `test_only_the_prescribed_set_changes`, `test_the_old_slots_next_prescription_reads_the_session_before`, `test_a_lifted_block_swaps_just_this_session` |
| For good skips the Slot | 17, incl. 150's `test_slot_and_prescribed_set_change_and_nothing_else`, both `test_the_new_slots_next_prescription_reads_those_sets`, `test_a_lifted_block_swaps_for_good` |
| Route defaults a missing `for_good` to true | `test_a_missing_for_good_is_a_400` |
| Core defaults a missing `for_good` to true | `test_for_good_must_be_a_bool[None]`, `test_a_missing_for_good_is_a_400`, `test_a_non_bool_for_good_is_a_400[None]` |
| `for_good = bool(for_good)` | 9: every `test_for_good_must_be_a_bool` and `test_a_non_bool_for_good_is_a_400` case, `test_a_missing_for_good_is_a_400` |
| Drop the Session-already-has refusal | `test_just_this_session_when_the_session_already_has_it`, `test_for_good_when_only_the_session_has_it`, `test_an_exercise_already_there_is_a_409[False-...]` |
| Drop the Card-already-has refusal | `test_for_good_when_the_card_already_has_it`, `test_an_exercise_already_there_is_a_409[True-...]` |
| `on_correction` only for good | `test_a_finished_session_routes_on_correction[False]` |
| `on_correction` always | 150's `test_an_open_session_does_not`, both 152 `test_an_open_session_does_not` |
| Drop `seed_floor` | 10, incl. both `test_the_new_slots_next_prescription_reads_those_sets`, `test_a_backfilled_set_moves_too` |
| `with conn:` → `if True:` | 150's `test_the_two_writes_are_one_transaction`, `test_a_lifted_block_swaps_just_this_session` (nothing commits the lone UPDATE) |
| Web: Swap only on unlogged blocks (open) | Playwright: 4 open-session tests, incl. `Swap shows on a logged block and on an unlogged one` |
| Web: Swap only on unlogged blocks (finished) | Playwright: both finished-session tests, both axe tests |
| Web: request always `for_good: true` | Playwright: `just this session sends for_good false...`, `a logged block swaps just this session as a Correction...` |
| Web: effect copy ignores the scope | Playwright: `the scope choice defaults to from now on and changes the effect copy`, `a logged block swaps just this session...` |
| Web: default scope just this session | Playwright: 5, incl. `the scope choice defaults to from now on...`, `the sheet names old, new and the calibration line...` |
| Web: no sets line | Playwright: 5, incl. `a logged block lists the sets that move...`, both axe tests |
