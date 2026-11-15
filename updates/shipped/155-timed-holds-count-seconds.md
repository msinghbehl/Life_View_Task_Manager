# 155 — A timed hold counts seconds, and asks no effort

Status: shipped
Batch: third gym feedback (152–155), 2026-11-14
Found by: the user, 2026-11-14 ("for planks i think rather than reps it should
be time in secs or minutes, right")

## Why

Plank already stores seconds in `reps` (`core/training/program_seed.py`
documents the 30–60 range as SECONDS held), and the user's 43 s and 40 s
landed correctly. But every screen says reps, and the set sheet offers the
effort picker, which is meaningless for a hold.

# Implementation spec

## Decisions

- **D1. Timed is derived, not stored.** An exercise is **timed** iff its
  catalogue `force` is `'static'` (live: Plank, Side Bridge, Plate Pinch,
  the isometric neck holds, Downward Facing Balance…). One helper in
  `core/training/exercises.py`, `is_timed(row)`, and nothing else decides
  it. No migration, no column: "never store a derived number" applies to a
  derived flag too. If the agent finds a `static` row that is clearly reps,
  report it rather than special-casing it.
- **D2. Seconds stay in `reps`.** No schema change; LVTM-0007's integer rule
  holds as is. Progression is unchanged (the range's top is reached by
  holding longer).
- **D3. Expose `timed: bool`** wherever a client renders a set or a range:
  exercise summary/detail, the open Session's prescribed sets, the finished
  Session page, `/sessions/today`'s preview slots. Check
  `tests/test_web_api_contract.py` still passes.
- **D4. Words and figures.**
  - Target line: `2 × 30–60 s` (not `reps`).
  - A set chip / logged set: `43 s`; 60 and over as `m:ss` (`1:05`).
  - The set sheet's field is **Seconds**, entered as whole seconds with the
    existing keypad.
  - **No effort picker** for a timed set, in the log, edit and add-later
    sheets; the write sends `rir: null`.
  - Everywhere else `reps` appears for a timed exercise (finished summary,
    Block Review, warm-ups if any), use seconds wording.
  Put the formatting in one place in `web/src/lib/` (beside `setEntry.ts`).
- **D5. The server refuses effort on a timed set.** `log_set`,
  `backfill_set` and `correct_set` reject a non-null `rir` for a timed
  exercise (400), so the data cannot drift from the UI. Check the live copy:
  every Plank set there has `rir` NULL already.

## Tests

- pytest: `is_timed` on Plank vs Push Up to Side Plank; the `rir` refusal
  on each of the three write paths; `timed` present on each read in D3.
  **Mutation proofs**: make `is_timed` always false; drop the refusal.
- Playwright (MSW): a Plank block reads `30–60 s`, the sheet says Seconds and
  shows no effort buttons, a 65 entry renders `1:05`; a rep exercise is
  unchanged. Update the visual specs that show Plank.
- `verify-lifeview`: new journey `train-timed-hold.mjs`: log a Plank set,
  assert `rir` NULL and `reps` = seconds in the DB. Run sheet-geometry sizes.

## Out of scope

- A countdown or stopwatch for holds.
- Holds with added load (weighted plank): the load field stays as it is.

## Shipped

**What changed.**
- `core/training/exercises.py`: `is_timed(row)`, true iff `force == 'static'`. Derived on every read; no column, no migration (D1).
- `core/training/session_log.py`: `require_no_effort_on_timed`, called by `log_set`, `backfill_set` and `correct_set`; a non-null `rir` on a timed exercise is a `ValueError`, so a 400 on all three routes (D5).
- `timed` on exercise summary and detail (`api_routes/training_exercises.py`), on every prescribed set (open Session, `/sessions/today`, the finished Session page) and on `/sessions/today` preview slots (`api_routes/training_sessions.py`), and on each Block Review diff entry, whose `summary` words a hold's range in seconds (`core/training/block_review_diff.py`) (D3).
- `web/src/lib/timedHold.ts` is the one place that words a hold: `43 s`, `1:05`, `30–60 s`. The target line, preview row, chips, set sheet (field `Seconds`, no effort picker, `rir: null`), edit and add-later sheets, finished page and the swap sheet's set list all go through it (D4). A done hold chip grows past 44px so `43 s` does not wrap.
- `web/src/lib/coverageTypes.ts`: the coverage types moved out of `trainingApi.ts`, which the new fields pushed over 300 lines.
- Plank progression is unchanged (D2).

**Findings, not acted on.**
- Live Plank sets: 2 (43 s, 40 s), both `rir` NULL, as the spec expected. The 8 live timed exercises are Downward Facing Balance, both Isometric Neck Exercises, Plank, Plate Pinch, Prone Manual Hamstring, Side Bridge and Standing Olympic Plate Hand Squeeze. None is clearly reps.
- A swap (150, 152) moves logged sets unchanged, so a set logged with an effort on a rep exercise and then swapped onto a hold keeps its `rir`. The sheet hides the picker and Save then clears it (`rir: null`); the server refuses only a write that carries one. No migration or special case was added.
- A warm-up ramp is displayed as `lb × reps` and can only appear for a compound exercise with a load; none of the 8 timed exercises is compound, so it was not reworded.
- The rep range keeps its hyphen (`8-10`) and a hold's range uses the en dash D4 writes (`30–60 s`).

**Tests.** `.venv/bin/pytest -q`: 4384 passed, 1 xfailed. `ruff check .` clean. `tests/formal`: 5 passed, 1 xfailed (the progression properties and the backfill-peaks open finding). `npx tsc -b` clean, `npx oxlint` 0 errors (1 pre-existing warning in `Sheet.tsx`). Full Playwright (chromium, mobile, firefox, webkit): 1115 passed, 4 skipped (already skipped). `scripts/privacy_scan.py --upstream main` clean.

**Visual baselines.** No existing baseline changed: no visual spec showed a Plank. Added 8 new ones (`training-timed-hold.visual.spec.ts`: Plank block and Seconds sheet, light and dark, 320 and 390).

**Journeys** (each on a fresh instance): `train-timed-hold` (new) on iPhone 13 light and iPhone SE dark, `train-log-and-edit`, `train-backfill`, `train-four-efforts` on iPhone 13 light and iPhone SE dark, `train-swap` both, and `train-sheet-geometry` (four sizes, both themes): all PASS. `train-log-and-edit` ignores `LV_DEVICE`/`LV_SCHEME`, so its SE-dark run was iPhone 13 light again.

**Mutation proof** (exact edit, run, original written back; every web mutant type-checks, `tsc -b` exit 0):

| Mutant | Red tests |
| --- | --- |
| `is_timed` always false | 10 in `test_155_timed_holds.py`, incl. `TestIsTimed::test_a_static_exercise_is_timed`, all three `test_*_refuses_an_rir`, `test_the_three_writes_answer_400`, `test_exercise_list_and_detail`, `test_the_previews_slots[static-True]`, `test_a_diff_says_seconds_only_for_a_hold[static-...]` |
| Drop the refusal (`if False:`) | `test_log_set_refuses_an_rir`, `test_backfill_set_refuses_an_rir`, `test_correct_set_refuses_an_rir`, `test_the_three_writes_answer_400` |
| `backfill_set` skips the refusal | `test_backfill_set_refuses_an_rir`, `test_the_three_writes_answer_400` |
| `correct_set` skips the refusal | `test_correct_set_refuses_an_rir`, `test_the_three_writes_answer_400` |
| Block Review summary drops ` s` | `test_a_diff_says_seconds_only_for_a_hold[static-...]` |
| Web: `formatHold` never uses `m:ss` | Playwright: `a set chip reads 43 s, and 60 and over read as a clock`, `says Seconds, offers no effort...`, `a correction sends seconds and rir null`, both axe tests |
| Web: effort picker shown on a hold | Playwright: 5, incl. `says Seconds, offers no effort...`, `editing a set keeps it effort-free...`, `saving it clears the effort...`, both finished-session tests |
| Web: field still says Reps | Playwright: 7, incl. `says Seconds, offers no effort...`, `the next set seeds from the last seconds held`, both axe tests |
| Web: target line ignores `timed` | `the preview and the open block read seconds, a rep exercise keeps its reps` |
| Web: a stale `rir` rides into the sheet | `saving it clears the effort: a hold sends rir null` |
| Web: chip ignores `timed` | `a set chip reads 43 s...`, `saving it clears the effort...` |
| Web: preview row ignores `timed` | `the preview and the open block read seconds...` |
| Web: finished target line ignores `timed` | `the finished session › reads seconds, and an added set is a Backfill with no effort` |
| Web: add-later sheet not timed | same finished-session test (`toHaveCount` on the effort group) |
| Web: log sheet seed not timed | `says Seconds...`, `the next set seeds...`, both axe tests |
| Web: swap sheet ignores `timed` | `the swap sheet › names a hold's logged sets in seconds` |
| Web: edit sheet target ignores `timed` | `editing a set keeps it effort-free and sends rir null` |

A first swap-sheet mutant (`countText(set.reps, false)`) failed `tsc` (unused `timed`) and proved nothing; it was redone as `timed && set.reps < 0`.
