# 149 — Add a set you missed to a finished Session (a Backfill)

Status: shipped (accepted pending orchestrator review)
Batch: second live gym session feedback (148–151)
Found by: the user, 2026-11-12: Finish was tapped by mistake after one set,
and "i couldn't log back in to log my rest of the session".
Blocked by: none. 150 needs it to re-enter today's sets.

## Why

A finished Session refuses every new set (`core/training/session_log.py`,
`_require_open_session`: "a caller that needs to add a set to a finished
Session's log has no route here, by design"). The refusal's reason was
*no audit trail*: an append nobody could tell apart from an honest set. The
act itself is LVTM-0025's **Backfill**, *the past was incomplete*, and it can
only **raise** that day's Completeness, never lower it.

User decision (2026-11-12): **add from the finished Session's page**, any day
after, labelled as added after finishing.

# Implementation spec

## Decisions

- **D1. The audit trail is an event record.** Migration `0042`:
  `ALTER TABLE logged_set ADD COLUMN logged_at TEXT` (an ISO instant,
  `%Y-%m-%dT%H:%M:%fZ`, written by the insert, the same form as
  `session.finished_at`). Existing rows stay `NULL` (unknown, never
  invented). "Added after finishing" is a fold: `logged_at > session.finished_at`.
  ⚠️ No UTC `date('now')`: an instant with `T%H` is allowed by
  `tests/test_clock_reads.py`; check before writing it.
  ⚠️ Read the memory note: a migration is live the moment it ships, and
  after cutover the history is append-only. 151 rebuilds `logged_set` after
  this, so it must carry `logged_at`.
- **D2. Core.** A new `backfill_set(conn, session_id, prescribed_set_id, reps,
  load, *, rir, source, today)` in its own module (or `session_correction.py`
  if it fits under 300 lines): requires a live, **finished** Session; appends
  at the next `set_no` with the same validation as `log_set` (reps/load/rir,
  no negative amounts); then calls `core.repair_hooks.on_backfill`, **never**
  `on_correction` (LVTM-0027: a Backfill never lowers a peak). `log_set`
  keeps refusing finished Sessions, and its docstring is updated to name the
  one route that exists now.
- **D3. HTTP.** `POST /sessions/{id}/sets/backfill` (or reuse
  `POST /sessions/{id}/sets` routing finished Sessions to `backfill_set`;
  pick one and say why). Whitelisted body, 409/400 with a reason for an open
  or voided Session. The UI-contract test must still match.
- **D4. UI.** On `FinishedSessionPage`, an **empty** chip becomes a button
  "Add set N" that opens the set sheet in add mode, titled "Add set N" with a
  banner tag **Backfill** and one line: "Adding a set you did but didn't log.
  This can only raise the day." A set added after finishing shows a small
  "added later" mark on its chip. The page's ⚠️ comment about empty chips is
  replaced, not left contradicting the code.
  `SessionFinished` (shown right after Finish) gets a link "Missed a set? Add
  it" to `/train/sessions/:id`.
- **D5. The formal skill.** `formal-verify-progression` triggers on
  `log_set/void_set/correct_set` changes. Add backfill to the generator if a
  property can say something about it (e.g. P3-style: backfilling a set
  equals having logged it before Finish), or record in its SKILL.md why not.

## Acceptance

- pytest: backfill on a finished Session appends at the next `set_no`,
  writes `logged_at`, routes `on_backfill` (spy on the module it is called
  from); refuses open and voided Sessions with a reason; refuses negative or
  bad rir. Completeness of that day rises.
- **Mutation proof** for each: swap `on_backfill` for `on_correction`; drop
  the finished-only check; drop `logged_at`. Each must fail a test.
- Playwright (MSW, server-shaped fixtures checked by
  `tests/test_web_training_fixture_shapes.py`): Add set on an empty chip,
  the Backfill banner, the "added later" mark.
- Real server: seed, open, log one set, finish, open `/train/sessions/:id`,
  add set 2 for that exercise; DB shows the row with `logged_at` after
  `finished_at`; `next_prescription` reads it.

## Built

- Migration `0042_logged_set_logged_at.sql`: a bare `ADD COLUMN logged_at TEXT`. Existing
  rows stay `NULL`. `append_set` (the one INSERT shared by `log_set` and `backfill_set`)
  stamps it `strftime('%Y-%m-%dT%H:%M:%fZ','now')`; `correct_set`'s replacement inherits
  the original's stamp, so correcting a set after Finish never reads as "added later".
- `core/training/session_backfill.py` `backfill_set` (own module: `session_log.py` is at
  290 lines). Live and **finished** Session only; same validation as `log_set`;
  `on_backfill`, never `on_correction`.
- **Route (D3): a separate `POST /sessions/{id}/sets/backfill`**, not `POST
  /sessions/{id}/sets` routed by state. LVTM-0025 says the two acts are never inferred;
  a stale page logging into a Session another tab just finished must not silently become
  a Backfill. Open or voided Session: 400 with a reason. Body whitelisted
  (`extra="forbid"`), amounts `Any`.
- UI: empty chip on `/train/sessions/:id` is `button "Add set N"`; `AddSetSheet` reuses
  `SetLogSheet` (`backfill` flag) with the Backfill banner; a set with
  `logged_at > finished_at` has a `+` and ", added later" in its name; `SessionFinished`
  links "Missed a set? Add it".
- D5: formal property P5 (a backfilled set equals one logged before Finish).

## Proof

- Migration 0042 on a `.backup` copy of the live DB (read-only backup; live DB still at
  version 41): applied once, 19 existing `logged_set` rows all `logged_at IS NULL`,
  `integrity_check` ok, second run a no-op.
- pytest: `tests/test_149_backfill_a_set.py` (23) and `tests/test_api_149_backfill.py` (18).
  Full suite 4253 passed, 1 xfailed (the pre-existing backfill-peaks finding).
- Mutants (each fails a named test, restored, `git diff` held only intended changes):
  `on_backfill` aliased/called as `on_correction` fails `test_a_backfill_never_lowers_the_peak`,
  `test_never_calls_on_correction`, `test_routes_on_backfill_*`; drop the finished-only check
  fails `test_an_open_session_is_refused_with_a_reason` and the API 400 test; drop `logged_at`
  fails `test_stamps_logged_at_after_finished_at` and 2 more; `correct_set` losing `logged_at`
  fails `test_a_correction_keeps_its_originals_logged_at`; UI: banner removed, added-later
  inverted and backfill posting to the log route each fail `training-set-sheet.spec.ts`.
- Formal: P5 added; mutants passing `rir=None` and `reps - 1` into `append_set` each fail P5
  alone. `tests/formal/test_progression_properties.py`: 5 passed.
- Playwright: full suite 1032 passed, 4 skipped.
- Real server (`verify-lifeview`, :8765): journey `train-backfill` PASS. The DB rows read
  set 1 `script` before Finish, sets 2 and 3 `web`, not voided, no `replaces_id`, `logged_at`
  after `finished_at`; the preview moved from 30.0 to 40.0 lb, so `next_prescription` reads
  the backfilled sets. `train-correct-finished` and `train-log-and-edit` updated (their empty
  chips are now Add set buttons); all `train-*` journeys PASS.
