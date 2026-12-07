---
name: verify-lifeview
description: Drive the real Life View web app (FastAPI + built React SPA, mobile viewport) the way a user does, against an isolated scratch instance with its own DB and port, and capture screenshot + DB evidence. Use to prove a web UI or API change works end to end, beyond pytest and the MSW-mocked Playwright suite, or when asked to "verify", "prove it works", "drive the app", or "show me it working".
---

# Verify Life View

⚠️ **To accept a change, run `scripts/verify-all` and cite its summary file** (`.verify-runs/verify-all-<UTC timestamp>.txt`). It runs `scripts/check.sh --e2e` and every journey below, each on `iPhone 13` light and `iPhone SE` dark (`train-sheet-geometry` sweeps its own sizes, once), and exits non-zero on any failure. This skill is how you drive one journey while you build it; `verify-all` is how it is accepted. Every journey must read `LV_DEVICE` and `LV_SCHEME` (`tests/test_journey_flags.py`).

`scripts/verify-all --quick` is for iterating, not accepting: Playwright runs the chromium and mobile projects only, and its summary says it is not an acceptance run. Journeys run `LV_JOURNEY_JOBS` (default 4) at a time, each on its own instance and port (below).

Proves a change by driving the **real** app: the built SPA served by the real `api.py`, writing to a real (scratch) SQLite DB. The Playwright suite in `web/tests/e2e/` mocks the API with MSW, and pytest never renders a page, so neither one catches a mismatch between UI and server. This skill does.

## ⚠️ The live app may run out of this checkout. Read this before anything else.

Run `scripts/deploy.sh doctor`. Until it says **CUT OVER**, launchd runs `com.lifeview.api` on **:8000** from this same directory, serving **`./web/dist`** and **`./lifeview.db`**, and `com.lifeview.bot` long-polls Telegram. After cutover the live app is `~/LifeView/app`, with its database at `~/LifeView/data/lifeview.db`. The rules below hold either way: ports 8000, 5173 and 4173 and the Telegram token are still live. So:

- **Never run `npm run build` in `web/`.** It overwrites `web/dist`, and the live app on your phone starts serving whatever is in the working tree. `lv-verify up` builds into scratch instead.
- **Never touch `lifeview.db`.** Every `scripts/*.py` call must pass `--db "$LV_VERIFY_DB"`; without it, it writes to the live DB. `pw.mjs`'s `seed()` adds the flag for you.
- **Never start `bot.py`.** Telegram allows one long-poll consumer per token, so a second bot steals updates from the live one. Telegram capture is out of scope here.
- **Never `launchctl` anything, and never use ports 8000, 5173 or 4173.** 5173 and 4173 belong to the Playwright suite's own servers.
- **Never source `.env`.** The verify API needs none of its keys. The one exception is `/block-review`'s *generate*, the only web route that calls OpenRouter (`api_routes/training_block_review.py`). Without a key it fails, and that is expected here: report it as unverifiable rather than wiring in the real key.

## Launch

```bash
.claude/skills/verify-lifeview/scripts/lv-verify up        # ~10s: tsc -b, vite build into scratch, uvicorn on :8765
eval "$(.claude/skills/verify-lifeview/scripts/lv-verify env)"   # exports LV_VERIFY_URL, LV_VERIFY_DB
```

`up` creates `.verify-runs/instance/` (gitignored). That holds a shadow app dir: a **copied** `api.py`, so its `Path(__file__)` finds the scratch `web/dist`, plus symlinks to `core/`, `api_routes/` and the other packages. It also holds a **fresh empty DB** (migrations run at startup and seed the six Areas: Fitness, Financial, Work, …) and `state/api.log`. It is ready when `/health` answers **and** `GET /areas` lists Fitness, which means the migrations have finished. Set `LV_VERIFY_PORT` to use another port. Every `up` starts from an empty DB, so re-run `up` after any `web/src` change, because the build is a snapshot.

One instance per name. `up` refuses to start if that name is already running or the port is taken. To run several at once, give each its own `LV_VERIFY_INSTANCE` (letters, digits, `-`, `_`; the directory becomes `.verify-runs/instance-<name>`) and its own `LV_VERIFY_PORT`; `env`, `doctor` and `down` take the same two variables. A port is claimed in `.verify-runs/ports/<port>` from before the build until `down`, so a second instance on it is refused. `scripts/verify-all` uses `j0`..`j3` on 8765..8768. Never 8000, 5173 or 4173.

## Doctor

```bash
.claude/skills/verify-lifeview/scripts/lv-verify doctor
```

Read-only. Checks that the pid is alive and owns the port, that `/health` answers, that the process's `LVTM_DB_PATH` is the scratch DB, that `/` serves the scratch build's `index.html`, and that the build is not older than `web/src`. Run it first whenever anything looks off. If anything shows `FAIL`, run `down` then `up`, and never drive the instance as it is.

## Drive

Journeys are Node scripts on Playwright (resolved from `web/node_modules`, so there is nothing to install). They run Chromium at **iPhone 13 / light** by default, because the app is mobile-first.

```bash
node .claude/skills/verify-lifeview/journeys/tick-habit.mjs
node .claude/skills/verify-lifeview/journeys/create-habit.mjs ["Habit name"]
node .claude/skills/verify-lifeview/journeys/complete-task.mjs
node .claude/skills/verify-lifeview/journeys/streaks-shields-linking.mjs   # needs a fresh `up`
node .claude/skills/verify-lifeview/journeys/area-page-redesign.mjs
node .claude/skills/verify-lifeview/journeys/link-task-to-goal.mjs
node .claude/skills/verify-lifeview/journeys/goal-plan.mjs                 # needs a fresh `up`; also LV_SCHEME=dark, LV_DEVICE='iPhone SE'
node .claude/skills/verify-lifeview/journeys/weekly-average.mjs            # also LV_SCHEME=dark, LV_DEVICE='iPhone SE'
node .claude/skills/verify-lifeview/journeys/today-countdown.mjs           # needs a fresh `up`; also LV_SCHEME=dark, LV_DEVICE='iPhone SE'
node .claude/skills/verify-lifeview/journeys/dusk-shell-growth.mjs
LV_DEVICE='Desktop Chrome' LV_SCHEME=dark node .claude/skills/verify-lifeview/journeys/dusk-shell-growth.mjs   # width and theme
node .claude/skills/verify-lifeview/journeys/train-log-and-edit.mjs        # the train-* journeys each need a fresh `up`
node .claude/skills/verify-lifeview/journeys/train-finish-guard.mjs
node .claude/skills/verify-lifeview/journeys/train-info-sheet.mjs          # also LV_SCHEME=dark, LV_DEVICE='Desktop Chrome'
node .claude/skills/verify-lifeview/journeys/train-increment-prompt.mjs
node .claude/skills/verify-lifeview/journeys/train-calibration.mjs
node .claude/skills/verify-lifeview/journeys/train-correct-finished.mjs
node .claude/skills/verify-lifeview/journeys/train-backfill.mjs
node .claude/skills/verify-lifeview/journeys/train-swap.mjs              # also LV_SCHEME=dark, LV_DEVICE='iPhone SE'
node .claude/skills/verify-lifeview/journeys/train-bodyweight.mjs
node .claude/skills/verify-lifeview/journeys/train-four-efforts.mjs        # also LV_SCHEME=dark, LV_DEVICE='iPhone SE'
node .claude/skills/verify-lifeview/journeys/train-sheet-geometry.mjs      # four phone sizes, both themes
node .claude/skills/verify-lifeview/journeys/train-timed-hold.mjs          # also LV_SCHEME=dark, LV_DEVICE='iPhone SE'
node .claude/skills/verify-lifeview/journeys/train-edit-cards.mjs          # also LV_SCHEME=dark, LV_DEVICE='iPhone SE'
node .claude/skills/verify-lifeview/journeys/train-cardio.mjs              # also LV_SCHEME=dark, LV_DEVICE='iPhone SE'
node .claude/skills/verify-lifeview/journeys/change-set-review.mjs         # also LV_SCHEME=dark, LV_DEVICE='iPhone SE'
```

To run journeys each on its own fresh instance (up, drive, down, failures included) and get one PASS/FAIL line per report:

```bash
.claude/skills/verify-lifeview/scripts/run-journeys tick-habit train-log-and-edit "LV_SCHEME=dark train-info-sheet"
```

To prove a new change, write a journey next to these on top of `scripts/pw.mjs`:

```js
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';   // Playwright's auto-retrying expect

await journey('my-feature', async ({ page, step, db, seed }) => {
  seed('tasks.py', 'add', 'Pay rent', '--area', 'Financial', '--due', '2026-11-01'); // precondition, via core
  await page.goto('/');
  await step('before');                       // full-page screenshot into the evidence dir
  await page.getByRole('button', { name: 'Mark "Pay rent" done' }).click();
  await step('after');
  const rows = db(`SELECT ... `);             // SELECT-only side-effect proof
  if (/* wrong */) throw new Error(JSON.stringify(rows));
}, { device: 'iPhone 13', colorScheme: 'dark' });   // options optional; 'Desktop Chrome' also works
```

- **Every `step()` probes control sizes.** A visible `input`, `textarea`, `select` or `button` that lays out under 24 x 24 CSS px is recorded as a problem naming the control and its size, which fails the journey (`scripts/probe.mjs`; ticket 138's 22px input, encoded). There is no allow-list: only what a person cannot see (hidden, transparent, clipped to nothing, off the page) is skipped. A finding here is a product finding; do not widen the probe to pass.
- **Handles:** ARIA roles and accessible names (`getByRole`, `getByLabel`). The app names its controls well, for example `Mark "<name>" done`, `nav[aria-label="Primary"]` with links Today/Growth/Areas, sections `aria-labelledby` an `h2` eyebrow, and each page has an `h1`. Never use coordinates or tab order.
- **Writes that flip optimistically** (ticks): wrap the click in `Promise.all([page.waitForResponse(...), click])` before checking `db()`, or the check races the write.
- **"Today" is the wall clock** (`America/Los_Angeles`). There is no date override in the running app. Date-dependent journeys seed relative to `new Date()`, and runs near midnight PT can flake.
- `seed(script, ...args)` runs `scripts/<script>` with `--db` set to the verify DB. Run `python scripts/<script> --help` to see the subcommands (habits, tasks, goals, allowances, entries, foods, exercises, quotes, seed_program, training). `training.py open|log|finish` builds past gym Sessions on a chosen `--date`, because the running app only reads the wall clock.

The feature map in [`features/README.md`](features/README.md) is the maintained list of what to drive and how. A proof that drives one convenient entry point is incomplete when the map lists others.

## Evidence

Each journey writes `.verify-runs/evidence/<UTC-timestamp>-<journey>/`:
- `NN-<step>.png` full-page screenshots, in order, of the action **and** the resulting state
- `report.txt` with PASS/FAIL, the URL for each step, and any **problems**: console errors, uncaught page errors, HTTP 5xx, failed requests. Any problem fails the journey.

The standards for a proof:
- Drive the real user path: bottom nav, links, buttons. Use `page.goto` only for the entry route. Never call the API directly to perform the action you are proving.
- Check side effects with `db()` as well as the screen. Most rules here are folds, so check the **log row** (for example `habit_completion` with `voided_at`/`source`), not a number you could recompute.
- Soft-delete only: proof that something was "removed" is a `voided_at`/`deleted_at` being set, never a missing row.
- Use `seed()` only to set up preconditions, never as the action under test.
- `net::ERR_ABORTED` failed requests appear under *notes*, not problems. Chromium reports the app's 204 DELETEs that way (the server log shows a clean `204`), and reload or close cancels in-flight fetches.
- Server-side detail is in `.verify-runs/instance/state/api.log`. Copy anything you need from it into the evidence dir **before** `down`.

## Cleanup

```bash
.claude/skills/verify-lifeview/scripts/lv-verify down
```

Kills only the pid `up` recorded, never anything by name, then deletes `.verify-runs/instance/` (shadow app, scratch build, DB, log). It **keeps `.verify-runs/evidence/`**. Run it after every attempt, failed ones included. Delete old evidence by hand when you no longer need it.

## Helpers

| Path | Use |
| --- | --- |
| `scripts/lv-verify up\|doctor\|down\|env` | instance lifecycle (bash, executable) |
| `scripts/pw.mjs` | `journey(name, fn, opts)`, which hands `fn` `{ page, step, db, seed }` |
| `scripts/probe.mjs` | the control-size probe `step()` runs (imported by `pw.mjs`) |
| `scripts/train.mjs` | `seedGym`, `seedFinishedRound`, `requireNoSessions` and the keypad/sheet handles the train-* journeys share |
| `scripts/verify-all` (repo root `scripts/`) | the one gate: check.sh --e2e, then every journey twice through `run-journeys`; one table, written under `.verify-runs/` |
| `scripts/run-journeys` | each named journey on a fresh `up`, `down` after it, one PASS/FAIL line per report (bash, executable) |
| `scripts/expect.mjs` | Playwright's `expect`, for use outside the test runner |
| `journeys/*.mjs` | runnable proofs, one per mapped feature where one exists |

Keep the map current as the app changes with `/maintain-verification-skill`.
