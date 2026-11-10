# 140 — Per-set effort, and correcting a logged set (core + API)

Status: shipped on branch `gym-opengym-ideas` (272a4ff), 2026-11-09, verified by the orchestrator (see PLAN.md).
Batch: first live gym session feedback (137–143)
Blocked by: 139 (both edit `core/training/progression.py`; land 139 first)
UI half: 141

## Why

From the user's first session (2026-11-09):

- "2nd set log not independent ... how many reps i felt were remaining or
  did i go till fail". Effort is stored **once per exercise**
  (`session_rir`, unique per `prescribed_set`), so set 2 overwrites set 1.
- "couldn't edit out an entry i already made". There is no edit path. The
  live Goblet Squat sets read 12 × 120 lb then 8 × 35 lb, almost certainly a
  mis-entry, and 139's calibration rule reads loads, so a wrong load now
  costs a wrong next weight.

User decisions: effort is captured **per set, optional**. Editing works on
**open and finished** Sessions, and on a finished one it is a labelled
**Correction** (LVTM-0025).

# Implementation spec

## Decisions

- **D1. Migration `0041_logged_set_rir_and_corrections.sql`.** Branch-only
  until `deploy.sh ship`, and append-only from then (memory: a migration is
  live the moment it ships).
  - `logged_set.rir INTEGER NULL CHECK (rir IN (0, 1, 3))`.
  - `logged_set.replaces_id INTEGER NULL REFERENCES logged_set(id)`.
  - Replace `ux_logged_set_prescribed_set_no` with the same unique index
    **`WHERE voided_at IS NULL`**, so a replacement can keep the set number
    of the row it corrects. `log_set` still numbers new sets
    `MAX(set_no) + 1` over every row, voided included (its docstring's
    monotonic argument stands).
  - No backfill of `session_rir` into `logged_set.rir`. Copying one
    per-exercise answer onto each set would fabricate per-set data.
    `session_rir` stays as a read-only legacy table.

- **D2. `log_set(..., rir: int | None = None)`.** It validates with the
  same bool-safe guard `set_rir` uses today (`isinstance(rir, bool)` first:
  `True == 1`).

- **D3. `correct_set(conn, session_id, logged_set_id, *, reps, load, rir,
  today, source) -> int`** in `core/training/session_correction.py`. In one
  transaction it voids the row (`voided_at`) and inserts a replacement with
  the **same** `prescribed_set_id` and `set_no` and `replaces_id` = the old id.
  It then calls `on_correction(conn, today, repaired_on=session.occurred_on)`,
  exactly as `void_set` does. Works on open **and** finished live
  Sessions (`_require_live_session`, not `_require_open_session`). It refuses:
  a voided row; a row from another session; a negative or invalid
  reps/load; and **a correction that changes nothing** (same reps, load and
  rir). The last raises, per CLAUDE.md's "a write that changes nothing must
  never answer `{"ok": true}`". Returns the new id. The old row survives,
  so the mistake stays visible (LVTM-0002).
  ⚠️ This is a Correction, never a Backfill. It may lower or raise a past
  verdict, and the docstring says so in the same terms as `void_set`'s.

- **D4. Progression reads per-set effort.** For a `prescribed_set`, the
  effort fed to the rule is the **minimum** non-null `rir` over its live
  sets: the hardest set decides, the conservative read. If no live set has
  one, fall back to the legacy `session_rir` row; else `None` (today's
  missing-RIR behaviour, unchanged). `session_progression`'s
  `basis.rir` reports the value used.

- **D5. API.**
  - `POST /sessions/{id}/sets` accepts optional `rir` (typed `Any` and
    validated in core, per CLAUDE.md's refused-field note).
  - New `PUT /sets/{logged_set_id}` with body `{reps, load, rir}` calls
    `correct_set` and returns `200 {"id": <new id>}`. `400` on a no-op or
    invalid value; `404` for an unknown id. Body fields are a
    **whitelist**: an unknown key is a 422, never silently dropped.
  - `DELETE /sets/{id}` (void) is unchanged.
  - `session_detail` returns `rir` and `replaces_id` on each logged set, and
    **drops** the exercise-level `rir` field.

- **D6. Delete the per-exercise write path in the same change** (pstack
  *migrate callers then delete legacy APIs*): `PUT /sessions/{id}/rir`,
  `core.training.session_log.set_rir`, `trainingApi.setRir`, `useSetRir`,
  and their tests. Rewrite `tests/test_api_block_review.py`'s `set_rir`
  setup to log `rir` per set. Delete `ExerciseBlock`'s per-exercise RIR
  row here too, since its route is gone, along with the e2e specs that drive
  it. 141 adds the in-sheet buttons. `tests/test_web_api_contract.py` must
  still pass.

## Tests (write first, watch each fail)

- `log_set` stores `rir`; rejects `True`, `2` and `-1`.
- `correct_set` on an open session and on a finished session: the old row is
  voided, the new row has the same `set_no`, `replaces_id` set, and the new
  values. Progression and Completeness re-fold to what they would be had the
  set been logged correctly in the first place: build that second DB and
  compare.
- `correct_set` refusals: voided row, wrong session, no-op, negative load.
- `correct_set` calls `on_correction` with the session's date. Spy on the
  module it is **called from** (CLAUDE.md's monkeypatch trap).
- Unique index: two live rows with one `set_no` still violate; a live
  replacement beside its voided original does not.
- D4: sets with rir `[3, 1]` give 1; `[None, None]` with a legacy
  `session_rir` of 3 gives 3; nothing at all gives `None`.
- API: the three routes above, including an unknown body key → 422 and a
  no-op PUT → 400.

**Mutation proof:** (a) correct in place with `UPDATE` (no void) and the
"old row survives" test fails; (b) `max` for `min` in D4 and its test
fails; (c) drop the no-op guard and the 400 test fails; (d) drop the
`on_correction` call and the spy test fails.

## Out of scope

The sheet, the chips, and the finished-session screen (141). Bot-side set
logging, which does not exist.
