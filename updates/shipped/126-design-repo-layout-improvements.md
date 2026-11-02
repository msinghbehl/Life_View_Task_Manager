# 126 — Design: repo layout improvements, ranked

Status: shipped — all seven built 2026-11-01, cut over 2026-11-01, economy moved 2026-11-02
Raised by: a structure review, 2026-11-01

The review found one layering breach and fixed it: `ModelCaller` moved to
`core.model_caller`, enforced by `tests/test_package_layering.py`. Nothing
else is broken. What follows is ranked by payoff per unit of risk. Each
item needs a yes before anyone starts it.

## 1. Run the live app from a deploy checkout, not the dev tree (high payoff)

launchd's `com.lifeview.api` and `com.lifeview.bot` have
`WorkingDirectory` set to this checkout. They serve `./web/dist` and write
`./lifeview.db`. Every footgun in CLAUDE.md, memory and the
`verify-lifeview` skill follows from that. `npm run build` ships to the
phone, a new migration file goes live on the next restart, and an e2e
build used to overwrite the app.

- Add a second worktree, for example `~/lifeview-live`, pinned to `main`.
- Point both plists' `WorkingDirectory` at it.
- Move the DB out of both trees via `LVTM_DB_PATH`, for example
  `~/Library/Application Support/LifeView/lifeview.db`. Update the backup
  plist and `privacy_scan.py`'s DB path to match.
- Deploy becomes:
  `git -C ~/lifeview-live merge --ff-only main && (cd ~/lifeview-live/web && npm ci && npm run build) && launchctl kickstart -k gui/$UID/com.lifeview.api`, plus the bot.
- Then the warnings in CLAUDE.md, `.claude/skills/verify-lifeview/SKILL.md`
  and the "checkout is the live app" memory can be retired.

Risk: it touches launchd, so the user does it, at a quiet moment, with the
backup verified first.

## 2. Give `bot_ops` back its no-network rule (small)

`bot_ops/execute_food_lookup.py::_nutrition_model` builds a real
`httpx.Client` and OpenRouter caller when `OPENROUTER_FOOD_MODEL` is set.
`telegram_client.py`'s docstring says `bot_ops` never does that. The fix
is for `bot.py` to build the food caller once and pass it down the capture
path. Then delete its `ALLOWED` line in `tests/test_package_layering.py`.
Risk: the change touches the live capture path for food, so drive it with
the verify skill before restarting the bot.

## 3. Split `telegram_client.py` by what it is a client of (small)

It holds the Telegram wrapper **and** the OpenRouter caller, so the API
process imports a file named after Telegram to get its LLM
(`api_routes/deps.py`). Split it into `clients/telegram.py` and
`clients/openrouter.py`, and let item 2 use the second. Restart both
services after.

## 4. Group `core/` into subpackages, after 124 lands (medium)

`core/` is 78 flat modules. Two clusters are large enough to name:

- `economy_*` has 10 modules, plus `xp_rates` and `heatmap`.
- Training has about 20: `block_review*`, `program*`, `session*`,
  `exercise*`, `progression*`, `slots`, `equipment`, `rest_days`,
  `effort`, `coverage*` and `training_*`.

Moving them to `core/economy/` and `core/training/` makes the domain map
visible from the tree. Leave the rest flat. Wait until ticket 124 has
shipped, because it edits `core/economy_*.py`. Do one cluster per commit,
with no shims, and run `tests/test_package_layering.py` and the full
suite after each.

## 5. Make the 300-line convention a ratchet instead of a wish (small)

There are 22 runtime files over 300 lines. `bot.py` is now 600, against
the 402 that CLAUDE.md still states, and
`web/src/components/today/CommitmentsByPeriod.tsx` is 531. A test could
record each one's current size as its ceiling: a new file over 300 fails,
and an existing one may only shrink. That moves the rule out of the
"docs only" row of CLAUDE.md's table. Split `bot.py` first. It is the
fastest-growing file and the one the live bot runs.

## 6. Slim CLAUDE.md (small, saves context every session)

CLAUDE.md is 505 lines and loads into every agent session. Its "Status"
section (lines 15–147) is history, covering the map tickets and the
stabilization pass. Move it to `docs/history.md`, keep a three-line
status, and leave Stack, Conventions and the enforcement table where they
are.

## 7. Rename `web/src/lib/gapApi.ts` (cosmetic)

The name meant "routes the server lacks". None are missing now, and its
header says so. It has 40 exports across 8 domains and 19 importers.
Splitting it into `entriesApi`, `versionsApi`, `motivationApi`, `sweepApi`
and so on, like the existing `trainingApi`/`viewsApi`, would match the
rest of `lib/`. Wait for 124 too, because `GrowthPage.tsx` is in its WIP.

## Considered and rejected

- **Nest `tests/` by package.** 179 flat files, 44 of them named by ticket
  number, are greppable, and pytest doesn't care. Moving them is churn
  with no new failure caught. Name new tests by behaviour instead.
- **Move `scripts/` into a package.** They are CLIs that use only `core`,
  which the layering test now enforces.

## Implementation log (2026-11-01)

Branch `refactor/126-layout`, fast-forwarded into local `main`. Nothing
pushed. Ticket 124's uncommitted files were never edited.

| Item | Commit | What changed | Proof |
|---|---|---|---|
| 6 | `7b39e18` | CLAUDE.md's history (130 lines) moved verbatim to `docs/history.md`; a short Status keeps the three open gaps. 505 → 390 lines. | every moved link resolves |
| 5 | `e76afdf` | `bot.py` (600 lines) split into the process (254) and `bot_transport/` (`messages`, `callbacks`, `state`). `tests/test_file_size_budget.py` pins 21 oversized files; growth or a new file over 300 fails. | 5 mutants of the cross-module state handoffs each fail `test_bot_transport_state.py`; before it, deleting either write left all tests green |
| 3 + 2 | `64bdd00` | `telegram_client.py` → `clients/telegram.py` + `clients/openrouter.py`. `bot_ops` had **two** live clients, not one: the food model *and* `transcribe`'s default argument. Both moved to `clients/openrouter.py`; `bot.py` builds the food caller and passes `food_model` down. Layering test now bans HTTP libraries below `clients/`. | each of the 10 `food_model` hops, dropped, fails `test_food_model_reaches_the_lookup.py`; two "no LLM" progression spies that could not fail were replaced, and a mutant of each now fails |
| 4 | `dbd8671` | 21 training modules → `core/training/` (`training_block` → `block`, `training_completeness` → `completeness`). | full suite; renames tracked as renames |
| 7 | `2844f3c` | `gapApi.ts` → 11 per-domain clients; 40 exports and every `api.*` call carried over. Nine components' `NOT_YET_ON_SERVER` claims, false since stabilization, now name their route. | `tsc`, contract test, e2e |
| — | `4d9cfc0` | Found on the way: Playwright reused whatever listened on :4173, which since 10-11 was a stale preview of the **live** `web/dist`, so `offline.spec.ts` never tested the code. Reuse is off now. `inbox.spec.ts` raced its own data; now auto-retrying. | 5/5 on a cold server |
| 1 | `e81af3f` | `scripts/deploy.sh` (`doctor`/`setup`/`render`/`cutover`/`rollback`/`ship`), plist templates in `deploy/launchd/`, runbook in `docs/provisioning-guide-mac.md`. | `tests/test_deploy.py` runs cutover and rollback in a sandbox with real SQLite files; 8 safety mutants each fail it |

End to end: `verify-lifeview`'s three journeys (tick a Habit, create a
Habit, complete a Task) PASS on the merged tree, with no console errors,
page errors or 5xx. Full suite 3953 passed, plus the one intended xfail (125).

### Deviations from the plan above

- **Item 1 uses a clone, not a worktree.** A worktree shares the dev
  repo's refs, so a branch operation in dev could break the live app. The
  layout is `~/LifeView/{app,data,logs}`, with no spaces in any path the
  shell scripts handle.
- **Item 4 left `rest_days` and `effort` in `core/`.** This ticket listed
  them, but they serve Habits and Allowances (tickets 103 and 105).
- **Item 2 found a second breach** (`bot_ops/transcribe.py`). The first
  layering test could not see it, because it imports `httpx` directly.

### First real cutover attempt (2026-11-02)

Failed at step 1, before anything was stopped or moved. Its safety
snapshot used `--tier daily`, and the 3am job had already written that
day's `lifeview-daily-<date>.db`, which `VACUUM INTO` will not overwrite.
The sandbox test never caught it because its backup dir started empty.
Fixed: `core.backup.labelled_snapshot` writes
`lifeview-pre-cutover-<date>-<time>.db`, and refuses tier names. Cutover
now also refuses an app that is not exactly `main`, since a fix reaches
the app only through `setup`. Both are tested against the failing case,
and mutants of each fail.

### Cutover (2026-11-01, 23:27 PT)

Second attempt succeeded. Before it, `lsof` showed only the bot (launchd
`com.lifeview.bot`, up since 10-11) holding the database. The API opens it
per request, and the backup job runs at 3am. Those are the three services
cutover stops, so nothing needed closing by hand. Checked afterwards:

- `doctor` reports CUT OVER. The API and bot run with working directory
  `~/LifeView/app`, exit status 0; the bot holds `~/LifeView/data/lifeview.db`.
  The dev tree has no `lifeview.db`.
- All 51 tables (6,667 rows) match `lifeview-pre-cutover-20261101-232742.db`
  row for row, and `integrity_check` is ok. The schema is at version 38.
- The API on :8000 serves the clone's build and the live data, with no
  errors in `~/LifeView/logs`.
- Not checked: a Telegram round trip. The user is to send the bot a message.

### Remaining

1. ~~The cutover itself.~~ Done 2026-11-01; see above. Deploy with
   `scripts/deploy.sh ship`.
2. ~~**`core/economy/`**~~ Done 2026-11-02, after 124 landed (`dcb02fb`):
   twelve modules (the ten `economy_*`, `xp_rates`, `heatmap`), plus
   `ring.py`, which the training move had missed, into `core/training/`.
   `core/` went from 78 flat modules to 45. Originally: `core/economy/` once 124 ships. 124's
   `core/economy/price.py` comments still name `core.training_completeness`,
   and its `api_routes/economy.py` docstring still names `gapApi.ts`. Its
   `growth.spec.ts` section-order test has the same `$$eval` race fixed in
   `inbox.spec.ts`.
3. ~~Stale preview~~ Stopped 2026-11-02 with the user's go-ahead. The full
   Playwright suite then ran for real: 647 passed on all four projects,
   `offline.spec.ts` included for the first time since 10-11. Originally: **A stale `vite preview` (PID 95852) still holds :4173.** Until it is
   stopped, `npx playwright test` refuses to start (by design now).
   Stopping it was blocked as a process this session did not start.
