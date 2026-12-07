# 151 — A "0-1 left" effort choice

Status: shipped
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

# Proof

**Built.** Codes are now `0` Failed, `1` 0-1 left, `2` 1-2 left, `3` 3+
left. One validator, `core.training.progression_rule.validate_rir` over
`RIR_CODES = (0, 1, 2, 3)`, serves `log_set`, `backfill_set`, `correct_set`
and the rule itself (it was two copies; a leaf module, so no import cycle),
and `scripts/training.py --rir` takes its choices from it. The legacy map
`_LEGACY_RIR = {0: 0, 1: 2, 3: 3}` lives in `progression_reads.py` only. The
sheet's radiogroup has four buttons (`setEntry.EFFORTS`), chips show
F / 0-1 / 1-2 / 3+. The API bodies needed no change (already whitelisted,
`Any`-typed, validated in core).

**Migration `0043`** follows 0019's rebuild: stash `logged_set` and its
`sqlite_sequence.seq` in TEMP tables, drop `logged_set_live` and the table,
recreate both with 0030 + 0041 + 0042's columns in the same order (CHECK
widened to `(0, 1, 2, 3)`), copy back by id with `CASE rir WHEN 1 THEN 2`,
restore `seq`, recreate the three indexes (the partial unique one
included). Only `replaces_id` references `logged_set`, so no other table is
emptied. `foreign_keys` stays on throughout.

**Live-copy proof** (`.backup` of `~/LifeView/data/lifeview.db`, opened
read-only; the "before" reads ran the pre-151 tree, `git archive c49d7d8`,
with its own runner to 0042; the "after" ran this tree's runner to 0043):

| | before (0042) | after (0043) |
|---|---|---|
| rows / ids | 19, ids 1-19 | 19, identical |
| `sqlite_sequence` | 19 | 19 |
| `rir` | NULL 18, 3 ×1 | NULL 18, 3 ×1 |
| `foreign_key_check` / `integrity_check` | [] / ok | [] / ok |
| 27 `next_prescription` + `progress_for_slot` + `stall`, `session_progression` 1 and 2, Completeness for both days | | identical (no translation needed) |

Same proof after replaying `live150.py` with the old code (its swaps and 12
backfills, effort written with the old codes): 31 rows, ids identical, seq
31 → 31, `rir` 1 ×8 → 2 ×8 (ids 20, 22, 24-29), every fold identical once
the old `rir` values are read through 1 → 2. Legacy `session_rir` keeps its
six 1s and three 3s; both live sessions are calibrating, so no fold reads
an effort today.

**Mutation proof** (each applied by exact edit, byte-restored after):

| mutant | fails |
|---|---|
| legacy map skipped (`legacy["rir"]`) | `TestLegacySessionRir::test_reads_in_the_new_codes[1-2]` |
| no `1 → 2` rewrite in 0043 | `TestMigration0043::test_old_1_becomes_2_and_nothing_else_moves` |
| CHECK left at `(0, 1, 3)` | `test_log_set_stores_each_effort_as_given[2]`, `test_the_hardest_set_decides_and_0_1_is_harder_than_1_2`, `test_only_3_plus_left_takes_two_increments[2-1]`, `test_api_140…::test_rir_is_stored_per_set`, plus the four `TestMigration0043` tests error |
| "0-1 left" dropped from `EFFORTS` | `training-set-sheet.spec.ts` "four efforts, hardest first, each one a radio" and "each effort is sent as its own rir…" |

**Real server.** `train-four-efforts` (new, self-seeding) logs one set with
each effort; `logged_set.rir` reads 0, 1, 2, 3 and the chips F, 0-1, 1-2, 3+,
PASS at iPhone 13 light and iPhone SE dark. Every train-* journey re-run on
a fresh instance, PASS; `train-sheet-geometry` (all four sizes, both themes)
now requires four effort buttons above the action bar.

**Runs.** pytest 4317 passed, 1 xfailed (the known backfill-peaks
finding); `tests/formal/test_progression_properties.py` 5 passed with the
generator emitting `rir` none, 0, 1, 2, 3; ruff clean; `tsc -b` clean;
oxlint one pre-existing warning (`ui/Sheet.tsx`); full Playwright 1059
passed, 4 skipped; `privacy_scan.py --upstream main` clean. The set-sheet
visual baselines were regenerated for the four-button row (the
finished-session ones are unchanged). A first full run caught
`training-bodyweight.spec.ts` still requiring three effort buttons (18
failures across three engines); it now requires four.
