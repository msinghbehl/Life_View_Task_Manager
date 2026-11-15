# 152 — Swap an exercise you already logged, or just for this session

Status: backlog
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
