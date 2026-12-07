# 175 — Cardio schema: Exercise kind, cardio Slots, the Bout

Status: ready-for-agent
Batch: cardio, slice 1 of [164](../backlog/164-design-cardio-is-part-of-training.md).
Decisions: [LVTM-0043](../../docs/adr/0043-cardio-is-a-bout-folded-like-a-set.md).

## Why

Every later cardio slice (logging sheet, folds, agent lines) needs somewhere
to put a cardio Exercise, a cardio prescription and a Bout. This slice is the
storage and the core writers only. No UI and no folds: next-range
progression, Gain, Stall, Coverage and Completeness are slice 3.

# Implementation spec

## Decided 2026-12-07 (orchestrator, under the user's standing go-ahead)

- **D0. Cardio lives in its own tables, never in `slot` / `prescribed_set` /
  `logged_set`.** This is LVTM-0043's argument, carried from the Bout to the
  prescription. A cardio row in `slot` would need dummy `target_sets`/`rep_lo`/`load`,
  and every strength fold (Coverage counts sets per muscle, and the dataset
  tags every cardio row `quadriceps`) would read it by accident. Separate
  tables make that structurally impossible, so slice 1 cannot move any
  strength number.
- **D0b. Distance is stored in metres. km/mi is a display setting**, decided
  in slice 2. This closes 164's open question on the storage side.

## Decisions

- **D1. Migration `0049_cardio.sql`** (append-only once shipped):
  - `exercise.kind TEXT NOT NULL DEFAULT 'strength' CHECK (kind IN ('strength','cardio'))`
  - `exercise.added_by TEXT NOT NULL DEFAULT 'dataset' CHECK (added_by IN ('dataset','user'))`
  - `cardio_slot(id AUTOINCREMENT, card_id FK, exercise_id FK, position INTEGER NOT NULL,
    min_lo INTEGER NOT NULL CHECK (min_lo > 0), min_hi INTEGER NOT NULL CHECK (min_hi >= min_lo),
    zone INTEGER NOT NULL CHECK (zone BETWEEN 1 AND 5), increment INTEGER NULL CHECK (increment IS NULL OR increment >= 0),
    notes TEXT NULL, seeded_after_session_id INTEGER NOT NULL DEFAULT 0, deleted_at TEXT)`
    plus a `cardio_slot_live` view. The range is in whole minutes. `increment`
    NULL means the default of 5, and 0 is an interval Slot that never grows.
    `seeded_after_session_id` has the same meaning as `slot`'s (0040).
  - `prescribed_bout(id AUTOINCREMENT, session_id FK, exercise_id FK, position,
    min_lo, min_hi, zone, notes)` is a frozen copy taken at Session open, with no
    `deleted_at`, exactly like `prescribed_set`.
  - `bout(id AUTOINCREMENT, session_id NULL FK, prescribed_bout_id NULL FK,
    exercise_id FK NOT NULL, performed_on TEXT NOT NULL (Pacific date),
    duration_s INTEGER NOT NULL CHECK (> 0), distance_m INTEGER NULL CHECK (> 0),
    zone INTEGER NOT NULL CHECK (1..5), avg_hr INTEGER NULL CHECK (BETWEEN 30 AND 250),
    source CHECK IN ('bot','web','script'), voided_at TEXT)`, with
    `CHECK ((session_id IS NULL) = (prescribed_bout_id IS NULL))`. A standalone
    Bout has neither id. Add a `bout_live` view and indexes on `session_id`
    and `performed_on`.
  - Existing rows are all `kind='strength'`, `added_by='dataset'`.
- **D2. Import.** `core/training/exercises_import.py` also imports
  `category == 'cardio'` rows, as `kind='cardio'`. Their muscles are written
  as the dataset gives them and are never read. The strength filter's other
  exclusions (stretching, plyometrics, …) stay. Update `scripts/exercises.py`'s
  docstring and its "(non-strength category)" count.
- **D3. User-added cardio.** `core.training.exercises.add_cardio_exercise(conn,
  name, equipment) -> int` takes `equipment` from the existing enum. It writes
  slug `user-<slugified name>` (refused if taken), `kind='cardio'`,
  `added_by='user'`, `level='beginner'`, `cues_json='[]'` and
  `images_json='[]'`, with no muscles. There is no user-added strength (0035).
- **D4. The strength paths refuse cardio.** `create_slot` / `edit_slot`
  (exercise swap) refuse a cardio Exercise with "… is cardio; it goes in a
  cardio Slot". `list_live_exercises` gains `kind=` defaulting to
  `'strength'`, so every current picker and the 172 `search_exercises` stay
  strength-only until slice 2/4 opt in. Check every caller.
- **D5. Cardio Slot writers, in `core/training/cardio_slots.py`.**
  `create_cardio_slot`, `edit_cardio_slot`, `delete_cardio_slot` and
  `reorder_cardio_slots`, mirroring `slots.py`: validation, the seed rule (a
  hand edit of exercise/range/zone re-seeds, and an increment-only or
  notes-only edit does not), a no-op edit refused, soft delete. They refuse a
  strength Exercise. Cardio Slots have their own position space within a
  Card and render after its strength Slots. Interleaving is out of scope.
  `refuse_emptying_card` counts both tables: a Card holding only cardio is
  not empty, and deleting its last strength Slot then is allowed.
- **D6. Session open.** `open_session` copies the Card's live cardio Slots
  into `prescribed_bout`, at the Slot's own `min_lo/min_hi/zone`. Progression
  of the range is slice 3. `void_session` behaves as it does for sets.
  Nothing else in `sessions.py` changes. The strength copy must be untouched
  byte for byte (run `formal-verify-progression`).
- **D7. Bout writers, in `core/training/bouts.py`.**
  - `log_bout(conn, session_id, prescribed_bout_id, duration_s, zone,
    distance_m=None, avg_hr=None, source)` needs an open Session.
  - `log_standalone_bout(conn, exercise_id, performed_on, duration_s, zone,
    …)` refuses a strength Exercise and a future date.
  - `void_bout` sets `voided_at`.
  - `correct_bout` is an in-place edit of duration, distance, zone or avg_hr,
    mirroring `correct_set`. Read `session_correction.py` and copy its
    contract, including what it refuses on an open versus a finished
    Session.
  - `backfill_bout` mirrors `backfill_set`.
  - All amounts are integers. A Bout is never negative and never zero-length.
- **D8. What this slice does not change.** No Bout, standalone or
  Session-bound, completes or uncompletes any Habit. That stays exactly as
  `finish_session` does it today for sets (slice 3 decides cardio's
  Completeness unit). No API route and no UI.

## Tests

- pytest, test-first:
  - the migration's CHECKs, one per constraint, including the
    session/prescribed pairing;
  - cardio import rows land as `kind='cardio'`;
  - `add_cardio_exercise`, including a duplicate slug being refused;
  - a strength Slot refuses a cardio Exercise and a cardio Slot refuses a
    strength one;
  - `list_live_exercises` defaults to strength;
  - the cardio Slot seed rule;
  - a Card with only cardio is not "emptied";
  - `open_session` writes `prescribed_bout` rows;
  - every Bout writer, including a refused future-dated standalone Bout and
    a refused negative or zero duration.
- **No strength number moves.** On a fixture with strength history,
  snapshot `audit_program` Coverage, `next_prescription` for every Slot, and
  the economy `growth`. Then add cardio Slots, open and log a Session with
  Bouts, and log a standalone Bout. Every snapshot must be equal.
- `formal-verify-progression`'s property suite stays green.

**Mutation proofs**, each in a fresh `mktemp -d`, cmp-checked and restored:
1. drop the cardio refusal in `create_slot`;
2. `list_live_exercises` default `kind=None`;
3. `open_session` skips `prescribed_bout`;
4. `log_standalone_bout` accepts a strength Exercise;
5. `refuse_emptying_card` counts only `slot`.

Gate: `scripts/verify-all` green; cite the `.verify-runs/` file.

## Out of scope

The logging sheet and display units (slice 2); every fold (slice 3); Change
set lines (slice 4); Apple Health (slice 5); interleaving cardio and strength
Slot order; the cardio-Habit auto-tick question (164 "Still open").

## Decided 2026-12-07 (orchestrator, on the implementer's stop-and-report)

- **D5 amended: a Card keeps at least one live strength Slot in this slice.**
  `refuse_emptying_card` counts strength Slots only; deleting a cardio Slot
  never empties a Card. D5 as first written jams the ring (`open_session`
  refuses a Card with no strength Slots, 153 D6), and admitting cardio-only
  Cards makes `completeness.py`'s `prescribed <= 0 → Fraction(1)` branch live,
  a free gym-Habit day. Slice 3 lifts the rule when it defines cardio
  Completeness. Mutation 5 becomes: `refuse_emptying_card` counts cardio
  Slots → deleting the last strength Slot is allowed and the next
  `open_session` raises.
- **Accepted: two read-side guards** so importing cardio moves no strength
  behaviour: `coverage_logged.suggest_swap` filters `kind='strength'`, and
  `slot_swap.swap_exercise` (both `for_good` paths) refuses a cardio Exercise
  through one shared helper in `core/training/exercises.py`.
- Accepted: the pinned dataset counts in `tests/test_exercises.py` and
  `tests/test_api_training_exercises.py` move with the import.

## Comments

**2026-12-07 — accepted by the orchestrator at `4a8dcda`.** Implementer's
`verify-all` PASS 52 steps (`.verify-runs/verify-all-2026-12-07T14-56-35Z.txt`,
final tree before commit). Re-verified: full pytest `5142 passed, 19 skipped`,
ruff clean; no strength fold file changed; mutant "drop the cardio refusal in
`create_slot`" re-run by hand (red), restored. The no-strength-number-moves
test compares two replayed DBs on Coverage, prescriptions, Completeness and
growth, with non-zero stakes asserted.

Departures accepted: D5 as amended; the two read-side guards; `correct_bout`
edits in place (no `replaces_id`); a value-identical cardio Slot edit is
refused; one live cardio Slot per exercise per Card; log writers call no
repair hook and standalone takes `today`; two old migration tests seed via
raw SQL (`tests/old_schema_seed.py`).
