# 155 — A timed hold counts seconds, and asks no effort

Status: backlog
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
