# 149 — Add a set you missed to a finished Session (a Backfill)

Status: backlog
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
