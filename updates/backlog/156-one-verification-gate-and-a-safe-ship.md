# 156 — One verification gate, and a ship that snapshots and smoke-tests

Status: backlog
Found by: the user, 2026-11-14 ("do we have a verification method for our app
to have you verify the work done, or when the app gets updated by subagents
how are we allowing our agents and you to verify all these changes?")

## Why

Verification exists in five layers (`scripts/check.sh`, `tests/formal/`, the
verify-lifeview journeys, mutation proofs, the orchestrator's re-check), but:

1. **`check.sh` never passes end to end.** Its privacy step scans the unpushed
   log against `origin/main` (242 commits behind GitHub), where 31 old commit
   messages carry private names. The finding is real, but it belongs to the
   push (ticket 121, which blocks pushing), and during development it hides
   every other result. Agents and the orchestrator run the steps by hand.
2. **There is no one command for "everything".** Which journeys run depends on
   the prompt. 10 of 20 journeys ignore `LV_DEVICE`/`LV_SCHEME` (found
   running `train-log-and-edit` "on iPhone SE dark", which ran iPhone 13
   light).
3. **`deploy.sh ship` takes no snapshot** before restarting, and the restart
   applies migrations. The nightly 03:00 snapshot is the only safety net.
4. **After a ship the only check is `GET /health`.** Nothing proves Today,
   Train or the Program actually load.
5. **`deploy.sh doctor` says `launchd backup runs from: (none)`**, which reads
   as "backups are off". They are on (nightly `lifeview-daily-*.db`); the
   backup plist has no `WorkingDirectory`, which is what `doctor` prints.

# Implementation spec

## Decisions

- **D1. `ship` snapshots before it restarts.** After `git pull` and the
  builds, before the first `kickstart`, take a labelled snapshot of
  `$DATA/lifeview.db` into `$BACKUPS` with the existing
  `scripts/backup.py snapshot --label pre-ship-<new short sha>`. If the
  snapshot fails, `ship` dies **before** restarting anything, naming why.
  On success it prints the snapshot path.
- **D2. `ship` smoke-tests the live app after `wait_healthy`.** A new
  `scripts/smoke.py <base_url>`: a fixed, curated list of **read-only GETs**
  (Today's read, the Growth view's read, `/programs`, the first Program's
  `/programs/{id}/next`, `/sessions/today` for it, the SPA index `/` and one
  client route such as `/train`, which must return the HTML shell). Each must
  answer 200 with the expected top-level shape. It prints one line per URL
  and exits non-zero on the first failure. On failure, `ship` exits non-zero
  and prints the failing URL, the previous app sha, and the pre-ship
  snapshot path. No automatic undo: an un-ship that restores a database is
  its own decision (out of scope).
  ⚠️ **The smoke must never write.** A test runs `smoke.py` against a fully
  seeded test app and asserts the database is byte-identical before and
  after (and `GET /sessions/today` opens nothing, which its own docstring
  promises). Base URL is an argument; `deploy.sh` passes its `LV_HEALTH_URL`
  base.
- **D3. `doctor` tells the truth about backups.** Replace the backup service's
  `runs from` line with its schedule from the plist
  (`StartCalendarInterval`, e.g. `daily 03:00`) and the newest
  `lifeview-daily-*.db` with its age. Print `WARN` when the newest daily is
  over 26 hours old or the plist is missing.
- **D4. `check.sh` passes when the work is clean.** Its privacy step scans
  tracked files (unchanged) and only the commit messages not yet on the local
  `main` (`--upstream main`), i.e. the work being checked. The 31 historical
  messages stay ticket 121's: add a line to 121 saying `check.sh` no longer
  reports them and the push grilling must run
  `privacy_scan.py --upstream origin/main` itself. Do not rewrite history.
- **D5. `scripts/verify-all`, the one gate.** Runs, in order, stopping at
  nothing (it reports everything): `scripts/check.sh --e2e`; then every
  journey in `.claude/skills/verify-lifeview/journeys/` via `run-journeys`,
  each twice (`iPhone 13` light, `iPhone SE` dark), except
  `train-sheet-geometry`, which sweeps its own sizes and runs once. It
  prints one summary table (step, PASS/FAIL, evidence or log path), writes
  it to `.verify-runs/verify-all-<UTC timestamp>.txt`, and exits non-zero if
  anything failed. It never touches `web/dist`, `lifeview.db`, the live DB or
  port 8000 (check.sh and the journeys already don't; keep it so).
- **D6. Every journey honours `LV_DEVICE`/`LV_SCHEME`.** Fix the ones that
  don't (all but `train-sheet-geometry`). Enforce it: a pytest that fails
  when a journey file under `journeys/` does not read both, with
  `train-sheet-geometry` the only allowed exception, named in the test.
- **D7. Write the rule down where agents read it.** In `CLAUDE.md`'s "Rules
  and what enforces them" table: "A change is accepted only on a green
  `scripts/verify-all`" (enforced by that script, whose summary file an
  agent report must cite) and "A ship snapshots first and smoke-tests after"
  (enforced by `deploy.sh` + `tests/test_deploy.py`). Point the
  verify-lifeview `SKILL.md` at `verify-all`. Change the "Run everything
  with `scripts/check.sh`" sentence accordingly.

## Tests

- `tests/test_deploy.py` (it already drives `deploy.sh` against real SQLite
  files and a fake `launchctl` through `LV_*` overrides): `ship` writes a
  `pre-ship-*` snapshot before the fake `kickstart` is called (order
  matters: record calls); a failing snapshot means no `kickstart`; a failing
  smoke makes `ship` exit non-zero and print the snapshot path; `doctor`
  prints the schedule and newest daily, and `WARN` for a stale one.
- `smoke.py`: passes against a seeded app (TestClient or an isolated
  `lv-verify` instance), fails with the URL named when one route 500s, and
  writes nothing (D2's byte-identical check).
- D6's journey-flags test.
- **Mutation proofs:** snapshot after the restart instead of before; ignore
  a snapshot failure; ignore a smoke failure; drop one journey's `LV_DEVICE`
  read; make the smoke call a POST. Each must turn a named test red.
- Finally, run `scripts/verify-all` itself, end to end, and cite its summary
  file. It must be green.

## Out of scope

- Pushing, CI changes, rewriting history (121).
- An automatic un-ship or database restore.
- Mutation-testing tooling (mutmut); proofs stay a convention for now.
