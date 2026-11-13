# 151 — A "0-1 left" effort choice

Status: backlog
Batch: second live gym session feedback (148–151)
Found by: the user, 2026-11-12, whose paper log records "0-1" for curls set 2
and chin-ups set 1, between the sheet's Failed and 1-2 left.
Blocked by: 149 (its migration adds `logged_set.logged_at`; this one rebuilds
the table and must carry it).

## Why

User decision: **add a 0-1 choice**: Failed / 0-1 / 1-2 / 3+.

The stored codes today are `0 = failed, 1 = 1-2 left, 3 = 3+ left`
(`logged_set.rir CHECK (rir IN (0, 1, 3))`, migration 0041; the legacy
per-exercise `session_rir`, migration 0030, uses the same codes). The hardest
set decides effort as the **minimum** code (`progression_reads.
logged_reps_and_rir`, formal P4), so codes must order hardest → easiest.

# Implementation spec

## Decisions (orchestrator)

- **D1. Codes become the upper end of the bucket: `0` Failed, `1` 0-1 left,
  `2` 1-2 left, `3` 3+ left.** Integer order stays hardness order, so `min`
  still means "the hardest set" with no rank table. Live data checked on
  2026-11-12: `logged_set` holds **no** `rir = 1` row (18 NULL, one 3), so the
  remap rewrites nothing that exists today, but the migration must still do
  it for any row that appears before ship.
- **D2. Migration `0043`** rebuilds `logged_set` with
  `CHECK (rir IN (0, 1, 2, 3))`, rewriting `rir = 1 → 2`. It carries every
  column (incl. 149's `logged_at`, `replaces_id`), every index (the partial
  unique `ux_logged_set_prescribed_set_no`), the `_live` view if there is
  one, foreign keys pointing at it, and `sqlite_sequence` (ids never reused;
  `AUTOINCREMENT`). Prove it on a `.backup` copy of the live DB: row count,
  ids, `max(id)` in `sqlite_sequence`, and every fold read unchanged before
  and after.
- **D3. `session_rir` is legacy and is not rebuilt.** Its `1` still means
  1-2 left; `progression_reads` maps it to `2` on read, in one place, with a
  comment.
- **D4. Progression is unchanged in effect.** `increments = 2 if rir == 3
  else 1`, so 0-1 jumps like Failed and 1-2. Say so in
  `progression_rule.py`'s docstring.
- **D5. Every writer and reader moves together:** `validate_rir` (both
  copies), the API bodies, `trainingApi.ts` doc comment, the set sheet's
  radiogroup (four buttons, still optional, each ≥ 24×24), chip labels, MSW
  fixtures, and `tests/formal/` generators plus
  `.claude/skills/formal-verify-progression/SKILL.md` (re-sync its commit).

## Acceptance

- pytest: `log_set(rir=2)` stores 2; `rir=1` now means 0-1; a legacy
  `session_rir = 1` reads as 2; the min across `[2, 1]` is 1.
  **Mutation proof:** skip the legacy mapping and watch a test fail; skip the
  `1 → 2` rewrite in the migration and watch the migration test fail.
- `tests/formal/test_progression_properties.py`: 4 passed.
- Playwright: four effort buttons, still optional, the 24×24 probe green.
- Real server: log a set with each of the four, DB shows 0/1/2/3.
