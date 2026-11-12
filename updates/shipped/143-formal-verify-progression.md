# 143 — Formally check the progression promises

Status: shipped on branch `gym-opengym-ideas` (de6b435), 2026-11-10. Verified by the orchestrator: 139's original bug fails P1 and P2 on its own. Its finding P1b was fixed by 146.
Batch: first live gym session feedback (137–143)
Blocked by: 139, 140
Method: pstack `create-formal-verification-skill`, following the existing
`formal-verify-backfill-peaks` skill (`tests/formal/`, Hypothesis over real
`core` writes).

## Why

139's bug is the costly kind for this module: a plausible-looking number
(open at 40 lb) that hurts the user or wastes a session, reached by a
sequence that ordinary unit tests did not think to write (a ramp-in session
whose sets all reach `rep_hi`). The fold is pure over an append-only log,
so generated logs through the real writes can check every case up to a
bound.

# Implementation spec

## Properties (each one plain sentence; each shown failing on a mutant)

- **P1. A jump is relative to a load someone lifted.** Whenever the next
  prescription is above every load in the judged session, the judged
  session's prescribed load was above 0 and was the base. Mutant: 139's
  original bug.
- **P2. Calibration never jumps.** Inside an exercise's 14-day window, the
  next load is one of the loads lifted in the judged session (D2), never
  load + increment. Mutant: let `progress_from_log` run inside the window.
- **P3. A correction equals logging it right.** For any session, logging
  sets then `correct_set`-ing one gives the same `progress_for_slot`,
  `stall` and Completeness as a fresh DB where that set was logged with the
  corrected values from the start. Mutant: progression reads voided rows.
- **P4. The hardest set decides effort.** Reordering a session's sets
  never changes its verdict. Mutant: last-set RIR in place of minimum.

Generators drive `core` only: `open_session`, `log_set` (with optional
`rir`), `correct_set`, `void_set` and finish, over dates spanning the
window boundary, loads including 0, and rep counts around `rep_lo`/`rep_hi`.

## Deliverable

`.claude/skills/formal-verify-progression/SKILL.md` with frontmatter, one
command, the bounds, the coverage record (files and functions) and the sync
commit, plus `tests/formal/test_progression_properties.py`. It runs inside
`scripts/check.sh`'s pytest. Any property the code breaks is a **finding**:
report it with the counterexample as steps in the code's words, and mark it a
strict xfail as the backfill skill does. Never weaken a property to pass.
