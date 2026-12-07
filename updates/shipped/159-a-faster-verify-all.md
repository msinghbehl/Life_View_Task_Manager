# 159 — A faster, steadier verify-all: Chrome-only while working, journeys in parallel, two flakes fixed

Status: shipped 2026-11-16 (8c6caa8, e09c9f6; verify-all PASS 44 at e09c9f6)
Raised by: the user, 2026-11-15, watching a 147a `verify-all` run for ~20
minutes ("why has this been running for so long?")

## Why

`scripts/verify-all` (156) takes about 20 minutes: pytest ~3, Playwright on
four projects (chromium, mobile, firefox, webkit) ~8–10, then 39 journey
runs one after another ~6. Agents run it while iterating, sometimes twice
per ticket, so most of a ticket's wall-clock time is the gate.

# Implementation spec

## Decisions

- **D1. Two modes, the full one stays the acceptance gate.**
  `scripts/verify-all` (no flag) is unchanged in coverage and remains what a
  ticket is accepted on (CLAUDE.md's rule). `scripts/verify-all --quick`
  runs Playwright on the **chromium** project only (`npx playwright test
  --project=chromium`; keep the `mobile` project too if it carries the phone
  viewport specs, and say which you chose and why) and is for iterating.
  The summary file's header names the mode, and a `--quick` summary must
  say plainly that it is **not** an acceptance run. `check.sh` gains the
  matching pass-through (e.g. `--e2e-quick`) rather than verify-all
  reaching around it.
- **D2. Journeys run in parallel, each on its own instance.** Today
  `lv-verify` has one instance directory (`.verify-runs/instance`) and one
  port (`LV_VERIFY_PORT`, default 8765), and refuses a second `up`. Give it
  an instance name (e.g. `LV_VERIFY_INSTANCE`, directory
  `.verify-runs/instance-<name>`, default unchanged) so N instances can run
  at once on N ports. `run-journeys` (or `verify-all`) runs up to
  `LV_JOURNEY_JOBS` journeys at a time (default 4), each on its own instance
  and a port from a fixed range that never includes 8000, 5173 or 4173
  (`lv-verify` already refuses those three; keep that). Every instance is
  torn down after its journey, failures included, as today.
- **D3. Output stays readable.** Results are collected and the summary
  table printed in the same order as today, whatever order the journeys
  finish in; each journey's log stays in `.verify-runs/logs/`.
- **D4. De-flake the two Growth checks** found by 147a's runs (both
  pre-existing, both timing): journey `dusk-shell-growth` on iPhone 13 light
  (after the centred force-click the chart-view radio's `aria-checked`
  stayed false; 2 of 3 solo reruns passed), and
  `web/tests/e2e/growth-monthly.spec.ts:34` (polls February's bar ratio
  until it settles, then reads October's height once, so a still-animating
  bar misses). Wait on a settled state, never on time. Run each 20 times
  in a row to show it no longer flakes.
- **D4b. A dead dev server fails fast and says so.** 2026-11-15, 147b's
  acceptance run: the Vite dev server (5173) crashed inside Node's V8
  (`abort: Lazy deopt after a fast API call with return value is
  unsupported`) and every later WebKit test timed out at 30 s: 87 failures
  that all passed on `--last-failed` (38 s). `verify-all` should notice the
  web server died (its log line, or the first connection refused) and report
  **one** failure naming it, then retry the affected tests once; a real
  failure must still fail. Check whether the crash is a known Node 24 bug
  and whether the e2e config can serve from `vite preview` (already used
  for dist-e2e) instead of the dev server.
- **D5. Nothing else changes:** which journeys run, the two device/theme
  passes, the exit code, `train-sheet-geometry` running once.

## Tests

- `tests/test_verify_gate.py` (exists): `--quick` passes only the chromium
  project (and mobile, if D1 keeps it) to Playwright and labels its summary
  not-for-acceptance; the full mode passes no `--project`; journeys run
  concurrently (use stub journeys that sleep and record start times) yet the
  summary order is stable; a failing journey still fails the gate; two
  instances never share a port or a directory.
- **Mutation proofs:** `--quick` running all projects; the summary order
  following finish order; two jobs given the same port.
- Report the wall-clock time of `verify-all` and `verify-all --quick`
  before and after, from real runs.

## Out of scope

- Dropping any test, journey or browser from the full gate.
- CI.
