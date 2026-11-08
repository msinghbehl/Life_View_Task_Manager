# 129 — The load you earned opens your next Session

Status: shipped 2026-11-07 on branch `gym-opengym-ideas` (decided by the user: automatic)
Batch: gym ideas from openGym (128–136)
Blocked by: [128 — a Session cut short still earns a load jump](./128-bug-a-short-session-earns-a-load-jump.md)

## The gap

`core.training.sessions.open_session` freezes `slot.load` onto the new
Session's `prescribed_set`. Only the Block Review's `apply`
(`block_review_diff.apply_program_diff`) ever writes `slot.load`, and a
Block runs 4–6 weeks. So you see `12,12,12 at 135 lb — earned the jump to
145 lb` after one Session, and the next one opens at 135 lb again, for up
to six weeks. openGym pre-fills the target its rule derived.

## Decision (the user, 2026-11-07)

**Automatic.** The next Session opens at the rule's computed load and
reps. Python still computes it, so LVTM-0033 holds. Editing a Slot's load
by hand still wins. The Block Review keeps sets, reps and exercise
changes.

## Questions the spec must answer

- How "editing a Slot by hand wins" is detected without storing a derived
  number. A Slot edited after its last finished Session is a new seed.
  That likely needs an edit instant on the Slot (a migration), or a
  version row.
- What the Block Review diff proposes once loads move on their own.
- What prescription a Session gets when the last Session of that Slot
  was incomplete (128), or voided.
- The ADR amendment to LVTM-0032/0033.

# Implementation spec

The rule that already exists (`progress_for_slot`) becomes the source of
the next prescription. The Slot is the **seed**: what a Session opens at
when there is no history after the Slot was last set by hand.

```
next_prescription(slot):
    last = most recent FINISHED, non-voided Session of this Slot's
           (card_id, exercise_id) pair whose id > slot.seeded_after_session_id
    if last is None:              -> the Slot's own values      (the seed)
    r = progress over last's frozen prescribed_set and its logged sets
    if r.status == "progress":    -> last's target_sets, r.next_rep_lo,
                                     r.next_rep_hi, r.next_load
    else (hold, needs_increment): -> last's frozen prescription, unchanged
```

## Decisions

- **D1. A hand edit re-seeds, by Session id, not by clock.** Migration
  `0040_slot_seed.sql` adds `slot.seeded_after_session_id INTEGER NOT
  NULL DEFAULT 0` (existing Slots get 0: every past Session counts).
  `create_slot`, and `edit_slot` whenever it writes `exercise_id`,
  `target_sets`, `rep_lo`, `rep_hi` or `load`, set it to
  `(SELECT COALESCE(MAX(id), 0) FROM session)`. Editing only
  `increment` or `position` does not re-seed. Ids are AUTOINCREMENT, so
  this is monotonic and tie-free, which a timestamp comparison is not.
  An edit made while a Session is open re-seeds past that Session: your
  edit wins over its result.
  - It is an event record (which Sessions came after the edit), not a
    derived number, so the "never store a derived number" rule holds.
    Say so in the migration's header comment.
- **D2. One floor for every reader.**
  `progression._recent_finished_prescribed_sets_for_slot` filters
  `s.id > slot["seeded_after_session_id"]`. So `progress_for_slot`,
  `stall` and `deload_candidate` all restart after a hand edit; a stall
  under the old prescription is not a stall under the new one.
- **D3. `next_prescription(conn, slot) -> dict`** with keys
  `target_sets, rep_lo, rep_hi, load`, in a new module
  `core/training/prescription.py` (progression.py is near its budget).
  Pure read, nothing written. It reuses `progress_for_slot`'s result, not
  a copy of the rule.
- **D4. `open_session` freezes `next_prescription(slot)`**, not the raw
  Slot values, and still runs `_validate_prescription` on what it
  freezes. LVTM-0032's freeze is unchanged: whatever is frozen stays
  frozen.
- **D5. The preview agrees with the open.** `GET /sessions/today`'s
  preview branch (`api_routes/training_sessions.py`) overlays
  `next_prescription` onto each `_slot_summary` (same keys, same shape),
  so the web needs no change, and what you preview is what opens.
- **D6. The Block Review's diff saves where you are back to the
  template.** `build_program_diff` emits an entry when
  `next_prescription(slot)`'s `(load, rep_lo, rep_hi)` differs from the
  Slot's stored values (`status: "progress"`, `applicable: True`,
  `current` = Slot values, `next` = `next_prescription`), plus the
  existing `needs_increment` entries (unchanged). Summary for a
  progress entry: `template 135 lb × 8–12 → you're at 145 lb × 8–12`
  (reuse `format_load`). Applying goes through `edit_slot`, which
  re-seeds (D1); because the seed now equals where you are, the next
  Session opens at the same prescription.
- **D7. Docs.** Amend LVTM-0033 (the rule now opens the next Session; the
  Slot is a seed; a hand edit re-seeds) and LVTM-0032 (a Session freezes
  `next_prescription`, not the raw Slot). Dated `## Amended 2026-11-07
  (ticket 129)` sections at the bottom of each. Update the docstrings in
  `sessions.py`, `progression.py` and `block_review_diff.py` that say
  only the Block Review moves a load.
- **D8. Budgets.** Every touched runtime file stays under 300 lines, or
  under its pin in `tests/test_file_size_budget.py`.

## Tests (new file `tests/test_129_the_earned_load_opens_the_next_session.py`)

1. Finish a Session at 3 × 12 at 135 lb (barbell, RIR 2) → the next
   `open_session` freezes 145 lb; `slot.load` is still 135.
2. A held Session (one set short) → next opens at the same frozen load.
3. A 128-incomplete Session → next opens unchanged.
4. A chain: 135 → earn → 145 → earn → 155 across three Sessions, the Slot
   never written.
5. Hand edit after a Session: earn at 135, then `edit_slot(load=1000)` →
   next opens at 100 lb, not 145.
6. Hand edit during an open Session (edit, then finish that Session with
   all sets at rep_hi) → next opens at the edited value.
7. Editing only `increment` does **not** re-seed: next still opens at the
   earned load.
8. A voided Session is ignored: the next opens from the Session before it.
9. Bodyweight Slot: earning bumps `rep_hi` on the next opened Session.
10. `needs_increment` (machine, no override) → next opens unchanged.
11. Preview route: `GET /sessions/today` preview shows 145 lb after test
    1's Session, matching what `POST /sessions` then freezes.
12. Block Review diff: after test 4, one entry `current.load 1350 →
    next.load 1550`; applying it writes 1550 to the Slot, and the next
    Session still opens at 155.
13. `stall` restarts after a hand edit: two holds, edit, one hold → False.
14. Migration: an existing Slot reads `seeded_after_session_id == 0`.

**Mutation proof required:** (a) `open_session` freezing raw Slot values
→ 1, 4, 11 fail; (b) drop the floor filter → 5, 6, 13 fail; (c) re-seed on
every edit including `increment` → 7 fails; (d) diff comparing against
`progress_for_slot` instead of `next_prescription` → 12 fails.

## Out of scope

- A load logged different from the prescribed one still progresses from
  the prescribed load.
- Showing "next: 145 lb" in the Card/Slot editor.
- 131's warm-ups and 132's plate math.

# Spec addendum (validator findings, 2026-11-07)

- **D9. Applying the Block Review never discards an open Session's
  result.** A hand edit during an open Session wins over it (D1, test 6).
  But `apply_program_diff` writes the values the open Session was already
  opened at, so seeding past it throws its earn away. Sessions 1 and 2
  earn, session 3 opens at 155, you apply, session 3 earns: the next
  should open at 165, and today it opens at 155. `edit_slot` gains a
  keyword-only `seed_floor: int | None = None`. `None` keeps today's
  `MAX(id)`. `apply_program_diff` passes the floor *before the oldest
  still-open Session*: `COALESCE((SELECT MIN(id) - 1 FROM session WHERE
  finished_at IS NULL AND deleted_at IS NULL), (SELECT COALESCE(MAX(id),
  0) FROM session))`. No HTTP route exposes `seed_floor`.
- **D10. The diff's words say where you stand, not that you just
  progressed.** Summary: `now 145 lb × 8–12 (Program: 135 lb × 8–12)`.
  In `core/training/block_review.py::_build_prompt`, replace the label
  "Mechanical progression results this Block, already decided by a
  fold" with "Where each lift stands now against the Program's written
  values, already decided by a fold". Keep the instruction "narrate
  them, never re-decide or contradict them". The empty fallback
  becomes "every lift is where the Program says".

## Tests added

15. **The diff reads where you are, not the last verdict.** Slot 135 →
    S1 earns → S2 opens at 145 and holds (one rep short) → one entry,
    `current.load 1350`, `next.load 1450`. Mutant: the diff takes
    `progress_for_slot`'s values instead of `next_prescription` → this
    fails (the validator ran exactly that mutant and all 15 passed).
16. **Apply during an open Session.** S1, S2 earn, S3 opens, apply the
    diff, S3 finishes at rep_hi → the next Session opens one jump above
    S3's load. Mutant: `apply_program_diff` uses the default floor →
    fails.
17. Test 6 (hand edit during an open Session wins) still passes
    unchanged.
18. Summary wording and the prompt label, asserted on strings.

## Comments

**Shipped 2026-11-07** (`d083187` plus the addendum commit). 19 tests in
`tests/test_129_…`; full suite 4099 passed + the known strict xfail;
ruff clean. Migration `0040` is new: it goes live only with
`scripts/deploy.sh ship`. The live DB has 0 Sessions, so no existing load
moves.

Mutation proof, re-run by the orchestrator:
- (a) `open_session` freezes the raw Slot → 9 fail;
- (b) seed floor dropped → 5, 6, 13 fail;
- (c) re-seed on increment-only edits → 7 fails (implementer);
- diff skips held Slots → 12 and 15 fail;
- `apply_program_diff` without `seed_floor` → only 16 fails.

The addendum's mutant (i), the diff taking `progress_for_slot`'s values,
turned out **equivalent**: a hold's `next_*` are the last frozen values,
which is what `next_prescription` returns. The validator's real failing
scenario was the diff *skipping* held Slots, and test 15 kills that.

Open, not fixed (predates 129): a finished Session is judged against the
Slot's *current* `increment`, so changing an increment afterwards can
change what an old Session is said to have earned.

Also found: `scripts/check.sh` fails its privacy scan on private names in
the 200 local `main` commits never pushed to `origin`. This branch's own
commits scan clean (`--upstream main`). That is ticket 121's territory.
