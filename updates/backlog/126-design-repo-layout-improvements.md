# 126 — Design: repo layout improvements, ranked

Status: needs-decision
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
