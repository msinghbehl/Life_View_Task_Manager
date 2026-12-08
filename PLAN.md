# PLAN

## ⏩ Designed 2026-12-06, unstarted: the goal-shaping agent

Grilled to a resolved design: [165](updates/shipped/165-the-goal-shaping-agent.md)
(9 slices), decisions in [LVTM-0042](docs/adr/0042-the-agent-proposes-only-the-app-applies.md),
terms **Change set** / **Re-shape** / **Standing fact** in `CONTEXT.md`.
Prerequisite for its cardio lines only: [164](updates/backlog/164-design-cardio-is-part-of-training.md)
(design resolved the same day: [LVTM-0043](docs/adr/0043-cardio-is-a-bout-folded-like-a-set.md),
terms **Bout** / **Zone**, 5 slices). Neither is ordered against the backlog yet.

**165 slice 1 = [166](updates/shipped/166-change-set-core.md) ✅ accepted
2026-12-06 at `2e36c4b`** on `claude/life-view-ai-agent-1b8b5e` (core only, no
surface; migration `0046_change_set.sql` — append-only once shipped). Slice 2 = [167](updates/shipped/167-review-and-approve.md) ✅ accepted at `b7072b2`
(migration `0047`). Slice 3 = [168](updates/shipped/168-the-mcp-server.md) ✅ accepted at `e41a2d5`
(`python -m mcp_server`, five tools, none approves). Specs drafted: 169 Standing facts,
170 Re-shape, 171 history lines, 172 Program lines, 173 system lines (uncommitted drafts in
`updates/backlog/`). **169 ✅ `894924d`, 170 ✅ `62a7bec`, 171 ✅ `9228f07`, 172 ✅ `003c185`, 173 ✅ `abb6672` (reminder lead → 174), 175 ✅ `4a8dcda` (cardio schema), 176 ✅ `19486af` (cardio logging), 177 ✅ `d1817e7` (next range + Completeness), 178 ✅ `dcfabab` (Gain/Stall/Coverage), 179 ✅ `a4256b7` (cardio lines). **165 slices 1–9 and 164 slices 1–4 done.** Backlog from this run: 174 (Task due time), 180 (Area NaN requests), 164 slice 5 (Apple Health).**
Shipped live 2026-12-07 at `86b3370` (migrations 0046–0049 applied; pre-ship snapshot `lifeview-pre-ship-86b3370-20261207-165705.db`). Claude desktop connected 2026-12-07: `life-view` in claude_desktop_config.json runs the live app venv's `python -m mcp_server` (backup `.bak-20261207`).

## ⏩ RESUME HERE (2026-11-28): finish 160, then 157

**Now:** live app at `b3efe1f` (all of 147); `main` at `c571835` (+159,
scripts only, nothing to ship). **160 ✅ `fe9fec1`**, accepted 2026-11-29
on own `verify-all` PASS 44 in 11m51s (`.verify-runs/verify-all-2026-11-29T06-07-00Z.txt`;
159's full gate was 17m38s, `--quick` now 7m50s). Own mutant (drop
`mockFitness`'s `filtered-list` route) fails exactly the 3 link-sheet tests.
Accepted residual (D3b): on Firefox, `offline.spec.ts:47`'s service worker
sends 5 fetches `page.route` cannot see; they get the e2e preview's 502,
never :8000. Awaiting the user's merge (tests/scripts only, nothing to ship).

**Order from here** (re-triaged 2026-11-28 with the user):
1. ~~160~~ done.
2. **157 ✅ accepted 2026-11-30** (verify-all PASS 44 at `620ad1a`,
   `.verify-runs/verify-all-2026-11-30T05-58-05Z.txt`). Orchestrator checks:
   own oracle over every object of a scrubbed copy pushed to a local bare
   repo (stub `gh`): 0 of 121 names (control: 172 objects / 45 names in the
   real repo), no tokens/tailnet/home path, `main` only; real refs untouched.
   Orchestrator fix `620ad1a`: the scan read `name` from `area` (its column
   is `label`), swallowed the error, and never scanned an Area; fixtures had
   the wrong schema. Next: merge, create the private repo (user's go-ahead),
   `git config lifeview.offsite <url>`, then the user's ship pushes.
   Was: **157** offsite copy of code + backups: biggest real risk (one laptop
   holds code, DB and every backup; GitHub 279 commits behind). One
   decision first: where the copy lives.
3. ✅ **158** gym polish accepted 2026-11-30 (`c6e5c83`; verify-all PASS
   44 at f1854a4): Gain on the finish receipt, days since each muscle,
   "chin ups" search, document scrolls + scroll-padding for the tab bar,
   `.goal-ends` wraps. Offsite copy's first push done on the 11-30 ship
   (main e3acdfc as 35ca19f7). Next: the user merges 158, then ships.
4. ✅ **125** accepted 2026-11-30 (verify-all PASS 44 at d67e9c3). The
   user chose "truth everywhere": LVTM-0040 supersedes 0027, a Best and the
   Level are pure folds, the scratch fix was rejected, the bot says
   `Level N (was M).` on a fall. Merged and shipped 11-30 (main 43ef198,
   offsite 528dd906).
5. **161** close a dated Goal (Achieved/Missed): specced 11-30. Nothing
   could call `mark_achieved`/`mark_missed`; found when the user asked to
   close the weight-loss Goal as Missed (target not met). ✅ accepted 11-30
   (verify-all PASS 46 at 8574086). Merged and shipped 11-30 (main c7b8bc3).
6. **162** a level Goal reads its weekly average (LVTM-0041, user-decided
   11-30: calendar Mon–Sun weeks, headline = last full week + week so far,
   verdict = last full week on/before the due date, every level Goal).
   ✅ accepted 11-30 (verify-all PASS 48 at e47665b). Next: the user
   merges and ships; then 163 is built. Merged 12-01 (main 8064124).
7. **163** the Overdue Check-in states the verdict (162's weekly average)
   and answers Achieved/Missed in Telegram behind a ✅; Extend added to the
   web sheet. ✅ accepted 12-01 (verify-all PASS 50 at caf11bc). Next: the
   user merges and ships before the Dec 8 Check-in.
8. **133** deload weight: restated against LVTM-0039's Stall; spec once a
   real Stall shows (calibration ends ~11-28) and after 132 can round.
9. **On a trigger:** 132, 121, 84, 94.

**The user's own steps:** the weight-loss Goal (due Dec 7, target not met)
can be closed as Missed from its sheet now, or answered from the Dec 8
Check-in once 163 ships; on Dec 1
weigh in, "Plan it" on the physique Goal, switch its countdown on.

## ⏸ (2026-11-14): backlog triage, the first agreed order

Branch `backlog-triage` off `main` (`5b81969`, live). Triage of every open
ticket against the code and the live DB (read-only), agreed by the user:

- **Tidied:** 137, 138 moved to `shipped/` (fixed in `7961d66`, live).
  **Closed (wontfix):** 46 (real-use unclassified rate 52 → 6 → 1 per month,
  all resolved), 135 (superseded by 152's "Just this session").
- **Order:**
  1. **147** make the gym commitment loud: starts with a grilling session.
  2. **157** (new) offsite copy of code + nightly backups: code, DB and
     every backup are on one MacBook; GitHub is 242 commits behind.
  3. **125** a late Entry lowers a shown peak: one decision (is open-period
     provisional XP a shown peak?), then the scratch-proven fix.
  4. **158** (new) gym polish: 134 + 136 + "chin ups" search + sticky
     chrome / tab-bar overlap on iPhone SE.
- **147 grilled** (`4f6f9e9`): Checkpoint (LVTM-0038), Gain/Stall
  (LVTM-0039), Countdown push (LVTM-0037); split into 147a–d.
- **147a ✅ `ab1457b` + fix `73ca1cd`**, accepted on `verify-all` PASS 40
  steps at `73ca1cd` (`.verify-runs/verify-all-2026-11-15T08-52-11Z.txt`).
  Agent: 18 mutants red, formal P6–P8 (P8 weak), live-copy table (Leg Press
  bar 220 × 13, due 11-26; Gains only DB Bench and Seated Cable Rows on
  11-12; nothing stalled). Orchestrator fix: the spec's D7 dropped ticket
  139's calibration exemption by omission; restored (`stall` is False when
  either Session is `calibrating`), test_139's original assertion fails
  without it; 147a's stall fixtures moved past day 14. Two pre-existing
  Growth flakes logged into **159**.
- **147b ✅ `81bb1e9` + fix `76b4f0f`**, accepted. Orchestrator re-verify
  at `76b4f0f`: own mutant (window floor `max(due, start)`) fails 4;
  `verify-all` 41/42 PASS with check.sh --e2e failing only on 87 WebKit
  timeouts after the Vite dev server crashed inside V8 (`Lazy deopt after a
  fast API call`), all 87 PASS on `--last-failed`
  (`.verify-runs/verify-all-2026-11-15T20-19-08Z.txt`; recorded in 159
  D4b). Agent's own run PASS 42 (`...19-59-20Z.txt`). Decisions added with
  the user: the weight-loss Goal ends Nov 30 (user answers it); the plan is
  set up on Dec 1 with that morning's weight; Checkpoints are judged
  automatically and are their own table (`goal_checkpoint`, migration
  0044; LVTM-0038 amended). Orchestrator spec fix: a strength month judges
  only misses inside it, every lift getting 2 weeks from the month's start.
  Live copy: plan as of 12-01 converts the Goal in place, links survive,
  December strength `in_progress`. Gym tick asks for a weight only on a
  day with no weigh-in (existing rule).
- **147c ✅ `33a7470` + fix `ba774ad`**, accepted on `verify-all` PASS 44
  at `ba774ad` (`.verify-runs/verify-all-2026-11-16T01-10-41Z.txt`). The
  agent hit the 5-hour usage limit mid-ticket and was resumed with its work
  intact. Orchestrator fix: D4's `slack == 0` made a linked daily Habit read
  at risk every morning (would have made 147d's push amber daily); now only
  a multi-day period's zero slack is a risk (test red first; the journey now
  seeds a 7-per-week Habit). Live copy with the weight-loss Goal switched
  on: at risk, 5.3 lb behind its line; target date still Dec 7 in the data
  until the user closes it Nov 30. Migration 0045 adds `goal.countdown`.
- **147d ✅ `ea5aac5`**, accepted: own mutant (dedupe key ignores the Goal)
  fails 2; agent's 20 mutants; `verify-all` at `ea5aac5` 43/44 PASS, the one
  FAIL the known `dusk-shell-growth` iPhone SE flake (chart-view radio
  `aria-checked`, 159 D4), PASS 3/3 on re-run
  (`.verify-runs/verify-all-2026-11-16T02-01-32Z.txt`). Live copy: sends once
  at 06:15, nothing at 06:40; the weight-loss Goal links only the weigh-in
  Habit, so no gym/eating lines until the physique plan on Dec 1.
- **147 complete** (a–d), parent moved to `shipped/`. Branch
  `backlog-triage` fast-forwarded into `main` at `b3efe1f` and **shipped
  by the user 2026-11-15** (doctor: app at `b3efe1f`), migrations 0044
  (`goal_checkpoint`) and 0045 (`goal.countdown`) live. The user: switch on
  the weight-loss Goal's "Count down every morning" now; close it Nov 30;
  "Plan it" on the physique Goal Dec 1 (morning weigh-in, end weight), then
  switch that on.
- **159 ✅ `8c6caa8` + `e09c9f6`**, accepted on `verify-all` PASS 44 at
  `e09c9f6` in 17m38s (`.verify-runs/verify-all-2026-11-16T07-51-17Z.txt`).
  `--quick` (chromium + mobile) 11m26s; journeys 4 at a time, ~5m → ~2m20s;
  the full gate only 1–3 min faster because pytest and Playwright grew.
  Both Growth flakes reproduced, then 20/20. D4b: the dev-server crash is
  Node/V8 (nodejs/node#66870, Node v25.9 here); `scripts/run-e2e` watches
  the servers, names a death once and reruns once, in full. Own mutant
  (a failed retry exits 0) fails `test_a_real_failure_on_the_retry_still_fails`.
  Fast-forwarded into `main` at `c571835` on 2026-11-27 (scripts only,
  nothing to ship).
- **160** (new, the user agreed 2026-11-27): Playwright runs against the
  built preview, not the dev server, removing the V8 crash's cause; service
  workers blocked except `offline.spec`; and the e2e preview no longer
  inherits the dev proxy to :8000, which since cutover forwards any unmocked
  `/health`/`/widgets`/`/views`/`/pinning` request to the live app.
  In progress.
- **Later, each on a trigger:** 133 (after calibration ends ~2026-11-28 and
  a stall happens), 132 (a barbell Slot enters a Card), 121 (only to update
  the public repo), 84 and 94 (documented decisions, nothing broken).

## ⏩ (2026-11-14): third gym feedback, tickets 152–156 (done, shipped)

Branch `gym-card-editor` off `main` at `b7de68d`. The live app is at
`b7de68d` (148–151 shipped by the user, migrations 0042/0043 applied). The
user re-entered session 2 by hand; read-only check of the live DB:

- Did **Dumbbell Bench Press** instead of Incline: the search could not find
  "Incline Dumbbell Press" (substring match) → **154**.
- Pullups was not swapped to Chin-Up, and now cannot be (150 refuses a block
  with logged sets) → **152**. The user asked why the module is not editable
  whenever: there is no Card editor at all → **153**.
- Plank should count seconds, not reps → **155**.
- ⚠️ Told the user, not ours to fix: curls went in as 20/18 (both arms), the
  agreed convention is per arm (10/9), so Card B's curl opens at 27.5 instead
  of 25; Seated Cable Rows set 2 is 9 (paper said 10, no effect).

Order: **154** (small; every picker uses it) → **152** (the user's Pullups)
→ **155** → **153** (needs all three). One at a time: Playwright pins ports
5173/4173 (`strictPort`), so parallel worktrees would collide.
Implementers: `pstack:poteto-agent`, sonnet high for 154/155, opus high for
152/153. Orchestrator re-verifies each with mutation proofs, journeys and a
live-copy replay, as for 148–151.

- **154 ✅ `4478ed4`**, accepted by the orchestrator: own mutation
  (prefix rule → equality) fails 3; 33 search/route tests green; live-copy
  ranking: "inclined dumbbell press" → Incline Dumbbell Press first,
  "incline dumbbell bench press" → 2nd (ties with Dumbbell Bench Press at
  3 words, name breaks it), "db shoulder press" and "chin up" first.
  Known weak spot, not fixed: "chin ups" misses `up` (2-char words only
  match exactly). `train-swap` PASS (`.verify-runs/evidence/2026-11-15T01-01-*`).
- **152 ✅ `e2c6925`**, accepted by the orchestrator: full pytest 4365
  passed / 1 xfailed (re-run); own mutation (swap keeps the old
  `prescribed_set.load`) fails 7; agent's 18-row mutation table incl. the
  over-aggressive "just this session writes the Slot"; full Playwright 1071
  passed / 4 skipped (agent); `train-swap`/`train-backfill`/
  `train-correct-finished` + 8 sheet-geometry sizes PASS
  (`.verify-runs/evidence/2026-11-15T01-2*`). Fresh live-copy replay:
  session 2 Pullups → Chin-Up for good moves sets 21–23 with every column
  intact, only Card B Slot 15 changes, every next prescription unchanged
  (Curl now 25: the user corrected the curls to 10/9 per arm). Additions
  beyond spec, accepted: "this session already has it" refuses in both
  scopes. ⚠️ Open: after a just-this-session swap, a for-good swap of that
  same block 409s ("0 live Slots … do X"); 153's Card editor is the way out.
- **155 ✅ `fb6a98f` + `f1db647`**, accepted by the orchestrator: own
  over-inclusive mutant (`is_timed` also true for `push`) fails 5; agent's
  table covers absent/never-timed and each write path's refusal; agent's
  full pytest 4384 passed / 1 xfailed, full Playwright 1115 passed / 4
  skipped. Orchestrator fix-up `f1db647`: the spec's en dash put
  `2 × 30–60 s` beside `2 × 12-15`; a hold now takes its caller's dash
  (target lines `-`, sheet subheadings `–`, as reps already did). Re-run:
  timed-hold/set-sheet/swap specs 198 passed; `train-timed-hold` PASS both
  devices (`.verify-runs/evidence/2026-11-15T02-14-*`). Live copy: 8 timed
  exercises (all `force = 'static'`), the two Plank sets have `rir` NULL.
  Known: `train-log-and-edit` ignores `LV_DEVICE`/`LV_SCHEME`; a swap onto a
  hold keeps the moved sets' `rir` until a re-save clears it.
- **153 ✅ `1ccce67`** (spec amended `90bbcbe`), accepted by the orchestrator.
  The implementer stopped on D4 and was right: Block Review's floor would let
  an open Session's frozen prescription fold over a page edit, reversing 129
  D1 (`test_06`). Amended to Option A: page edits keep `PATCH /slots`'
  default floor; D3 prefills and sends all four figures. Built:
  `/train/program` ("Edit cards" from `/train`), `SlotEditSheet`, shared
  `ExercisePicker`, `GET /programs/{id}/next`, `core/training/slot_rules.py`
  (one live Slot per exercise per Card; never empty a Card; both 409).
  Orchestrator re-run: full pytest 4412 passed / 1 xfailed; own mutant
  (last-Slot guard `<= 0`) fails 3; card-editor/swap/hold specs 139 passed;
  privacy clean. Agent: full Playwright 1174 passed / 4 skipped;
  `train-edit-cards` + swap + hold + geometry PASS
  (`.verify-runs/evidence/2026-11-15T02-4*`). Live copy: no duplicate Slots;
  Card B curl edited to 10-12 keeps 25 lb (range-only would have reset to 0).

**152–155 merged (`e3e5bdf`) and shipped by the user, 2026-11-14.**

- **156 ✅ `f9eb9c2`** (branch `verify-gate`), accepted by the orchestrator:
  `scripts/verify-all` (check.sh --e2e + every journey on iPhone 13 light and
  iPhone SE dark, one summary file) is the acceptance gate, written into
  CLAUDE.md's enforcement table. `ship` snapshots (`pre-ship-<sha>`) before
  restarting, and runs `scripts/smoke.py` (read-only GETs) after
  `wait_healthy`. `doctor` prints the backup schedule and newest daily's age
  (backups were always running; "(none)" was the missing WorkingDirectory).
  `check.sh` scans commit messages against local `main`; the 31 historical
  ones are 121's (noted there). Orchestrator re-run: `check.sh` exit 0 (4438
  passed / 1 xfailed); 156's own tests 34 passed; own mutant (capture the
  previous sha after the pull) fails the smoke-failure test; `doctor` live
  read OK. Agent's `verify-all`: PASS, 40 steps
  (`.verify-runs/verify-all-2026-11-15T04-21-32Z.txt`). Noted:
  `dusk-shell-growth` on iPhone SE needed a centred click for the Growth
  chart-view radio (Playwright parks it under the tab bar); no product change.
  First real `ship` (user, 2026-11-14 20:49): snapshot
  `lifeview-pre-ship-c963ef9-20261114-204902.db` (integrity ok, schema 43),
  all 10 smoke GETs 200, app at `c963ef9`.

## ⏩ (2026-11-12): second live gym session feedback, tickets 148–151

Branch `gym-session-2-feedback`, stacked on `create-habit-weekdays` (145, not
yet merged). The live app is at `8cf21c2` (137–146 shipped by the user).

The user's second session (live session 2, Card B, 2026-11-12) logged **1 of
18** sets: Finish sits beside the rest timer and was tapped for it. The user
kept the rest on paper. User decisions, 2026-11-12:

- Late sets: **added from the finished Session's page** (a Backfill) → 149.
- The four exercises done differently are **Card B for good** → 150.
- Dumbbell weights are **per hand**; alternating curl reps are **per arm**.
- "0-1 left" becomes **its own effort choice** → 151.
- Orchestrator's call (no question): rest timer to a sticky top bar, Finish
  to the end of the list with a two-tap guard when sets are unlogged → 148.

Order: **148** (urgent: before the next workout) → **149** → **150** → **151**.

- **148 ✅ `ba50b83`**, accepted by the orchestrator: guard mutant fails 3 of
  `training-finish.spec.ts`; full Playwright 1017 passed / 4 skipped;
  real-server `train-finish-guard`, `train-log-and-edit`, `train-info-sheet`
  PASS (`.verify-runs/evidence/2026-11-13T07-25-*`). Found on the way: the old
  footer's `sticky` never stuck (`.page__scroll` is an inert overflow
  ancestor); `/train` opts out with `page__scroll--flow`. Other standalone
  pages likely have the same inert sticky (not fixed).
- ⚠️ `scripts/check.sh` exits 1 at the privacy scan on this branch: it scans
  the unpushed log against `origin/main` (233 commits behind), and **31 old
  commit messages carry private names**. `privacy_scan.py --upstream main`
  is clean. Pre-existing; it matters the day anything is pushed (121).
- **149 ✅ `c87a10f`**, accepted by the orchestrator (hook-swap + finished-check
  mutant fails 6; `train-backfill`, `train-correct-finished`,
  `train-finish-guard` PASS at `.verify-runs/evidence/2026-11-13T07-59-*`):
  migration `0042` adds `logged_set.logged_at`;
  `core/training/session_backfill.py` `backfill_set` routes `on_backfill`;
  `POST /sessions/{id}/sets/backfill`; empty chips on `/train/sessions/:id`
  are "Add set N" with a Backfill banner, added-later sets wear a "+".
  Formal P5 added. `correct_set` carries the original's `logged_at`.
  151 must carry `logged_at` when it rebuilds `logged_set`.
- **150 ✅ `3998aa0` + orchestrator fix-up**, accepted: a swap also zeroes
  that Session's frozen `prescribed_set.load` (else a finished Session with no
  sets reopened at the old exercise's weight; proven red first), and the sheet
  says "Its weight starts over at what you lift." (the "fresh 2-week
  calibration" line was false for an exercise another Card already does).
  Re-run by the orchestrator: live-copy replay (table below holds), pytest
  4292 passed / 1 xfailed, Playwright 1056 passed / 4 skipped, `train-swap` +
  `train-backfill` PASS (`.verify-runs/evidence/2026-11-13T08-36-*`).
  Original build note:
  `core/training/slot_swap.py` `swap_exercise` + `POST /sessions/{id}/swap`
  (one transaction; Slot to the new exercise at load 0, increment NULL,
  re-seeded at `session_id - 1` so the swapped Session stays in its
  history; `on_correction` only when finished; four D2 refusals). `Swap`
  tool on unlogged blocks, open and finished. Live-copy proof: Card B opens
  Incline DB Press 45, DB Shoulder Press 25, Seated Cable Rows 130, Chin-Up
  bodyweight, Leg Press 220; Card A/C unchanged. `train-swap` journey added.
  No migration. ⚠️ Open: a finished Session swapped with no sets added
  opens next at the OLD exercise's frozen load (D2 changes only
  `prescribed_set.exercise_id`); not hit live, where every Card B load is 0.
- **151 ✅ `0d9c454` + `ce0a2d5`**, accepted: orchestrator re-ran 0043 on a
  fresh live copy (19 rows, ids/values/`sqlite_sequence` identical, FK and
  integrity clean, schema differs only by the widened CHECK + `logged_at`);
  dropping the 1→2 rewrite fails `TestMigration0043`; `train-four-efforts`,
  `train-swap`, `train-backfill` and 8 sheet-geometry sizes PASS
  (`.verify-runs/evidence/2026-11-13T09-3*`). **148–151 ready to merge.**
  Effort codes are now
  0 Failed, 1 = 0-1 left, 2 = 1-2 left, 3 = 3+ left. Migration `0043` rebuilds
  `logged_set` (0019's stash-and-rebuild; `sqlite_sequence` restored) with the
  CHECK widened and every old `rir = 1` rewritten to 2. Legacy `session_rir` is
  not rebuilt; `progression_reads._LEGACY_RIR` reads its 1 as 2. One
  `validate_rir` (`progression_rule`) now serves log, backfill, correct and
  the rule. Four buttons in the sheet; `train-four-efforts` journey added.
  ⚠️ Sets entered as 1 before `0043` ships read as "1-2 left" after it, so a
  paper "0-1" entered early must be corrected to 0-1 left once it ships.
Migrations: 149 = `0042`, 151 = `0043` (rebuilds `logged_set`, carries 0042).

### Session 2's sets, to re-enter after 149 + 150 ship (the user does this in the UI)

Do the four swaps first (150), then add each set (149). Bodyweight = 0.
Enter the two "0-1" efforts only once 151 ships, with its "0-1 left" button.

| Card B slot | Set 1 | Set 2 |
|---|---|---|
| Leg Press | already logged: 160 lb × 20, 3+ | 220 lb × 13, 1-2 |
| Incline Dumbbell Press (was Machine Bench Press) | 35 × 13, 3+ | 45 × 10, 1-2 |
| Dumbbell Shoulder Press (was Cable Shoulder Press) | 20 × 18, 3+ | 25 × 11, 1-2 |
| Dumbbell Bicep Curl | 25 × 10, 1-2 | 27.5 × 9, 0-1 |
| Seated Cable Rows (was Bent Over Two-Dumbbell Row) | 100 × 16, 1-2 | 130 × 10, 1-2 |
| Chin-Up (was Pullups) | bodyweight × 4, 0-1 | bodyweight × 3, 0-1 ("probably 1 more") |
| Plank | 43 s | 40 s |
| Butt Lift (Bridge), Calf Press | not done | |

## ⏸ Earlier resume note (2026-11-11)

- **145** (create form: Save with no weekdays; "try Telegram" copy) is fixed on
  branch `create-habit-weekdays` (`0bd40c3`), check.sh green, **waiting on the
  user to say merge**.
- **147** (make the gym commitment loud: a morning "days left" number, a
  louder streak in the app, carrying over to eating right) is **parked** in
  `updates/backlog/147-…`. It conflicts in part with LVTM-0015 (no fact
  pushes; three push kinds), LVTM-0021 (the alert zone admits by rule) and
  LVTM-0036 (red is for real failures). **Grill it with the user before any
  spec.**
- The user still has to run `scripts/deploy.sh ship` for 137–146, then remove
  the two Goblet Squat sets from Train → "Last session".

## ✅ MERGED TO MAIN (2026-11-11, fast-forward to 8cf21c2): first live gym session feedback, tickets 137–146

All of 137–146 are on `gym-opengym-ideas` and verified by the orchestrator
(`scripts/check.sh` 4211 passed; 24/24 real-server journeys; formal P1–P4
green). **Waiting on the user:** say go to merge into `main`, then the user
runs `scripts/deploy.sh ship` (migrations 0040, 0041), then removes the two
Goblet Squat sets from Train → "Last session" before the next workout.
145 (create-habit weekdays; Train link on non-due days) is untriaged.

### Trail

The user ran their first real session on 2026-11-09 (live DB session 1, run on
`main`, so **without** 128–131) and gave six pieces of feedback. Every one was
reproduced against the real server or the live data before any spec was
written. **Branch `gym-opengym-ideas` must not merge until 139 ships:** its 129
would open the next session at 40 lb leg curls / 5 lb bench / 15 lb rows.

User decisions (2026-11-09): calibration = next session opens at the heaviest
in-range weight, then **two weeks** of calibration per exercise; effort is
**per set, optional, in the sheet**; editing works on **open and finished**
sessions (finished = labelled Correction); **one keypad, tap a field**.

| # | Ticket | State |
|---|---|---|
| 137 | ⓘ blanks the app (muscles shape) + screen error boundary | ✅ fixed, proven on the real server |
| 138 | smallest-jump input 22px wide | ✅ fixed, proven on the real server |
| 139 | calibration session jumps from 0; 14-day calibration window | ✅ on the branch (`8ea0565`); orchestrator re-ran mutant (a) and the live-copy prediction: 35/140/35/17.5/100/100/40/0/0 lb |
| 140 | per-set effort + `correct_set` (migration 0041) | ✅ on the branch (`272a4ff`); orchestrator: 0041 applies to the live copy, next weights unchanged, Goblet cleanup dry-run opens Goblet at 0, min→max mutant caught |
| 141 | set sheet: typed weight, remembered reps, effort, edit, finished-session view | ✅ on the branch (`a1d69bb`); orchestrator re-ran its real-server journey on a fresh instance: PASS, rows match. SE effort-row overlap moved to 144 D5 |
| 142 | verify-lifeview drives the gym (map, journeys, control-size probe, server-shaped fixtures) | ✅ on the branch (`92941bb` + `fix(142)` tap targets). Probe failed 20/31 runs on real undersized controls; fixed in CSS; orchestrator re-ran all 24 runs on fresh instances: 24 PASS. Label-counts-as-tap-target rule kept. Findings filed as 145 |
| 143 | formal-verify-progression (Hypothesis properties P1–P4) | ✅ on the branch (`de6b435`); orchestrator: 139's original bug fails P1+P2 alone. Found P1b |
| 146 | a jump builds on the load lifted, not the plan (143's P1b; user chose "jump from what you lifted") | ✅ on the branch; 3 mutants caught; check.sh 4211 passed |
| 144 | bodyweight is a load, not an unknown (leg raise, calf raise) | ✅ on the branch (`b743b81`); orchestrator re-ran its 5 real-server journeys fresh (PASS) and the all→any mutant (caught). Known gap: the finished-session edit sheet scrolls ~64px at 320×568 |

Flow per ticket: spec in the ticket → `pstack:poteto-agent` implements (model
per `~/.claude/rules/pstack-models.md`: sonnet high; 143 opus high) → a fresh
validator reviews adversarially → the orchestrator re-runs the mutation proofs
and the real-server journey. One at a time; commit before every dispatch.

Order: 140 → 141 → 144 → 142 → 143.

**Live-data cleanup, after ship and before the next session.** Session 1's two
Goblet Squat sets (12 × 120, 8 × 35) were really a **Smith Machine Squat** done
by mistake: 10 × 50 lb and 8 × 70 lb total plates, 3+ left on both. The user
will do real goblet squats next time, so the user **removes both sets**
through 141's finished-session screen. They are not corrected to the Smith
numbers, which would settle the kettlebell calibration at 70 lb. The program
has no Smith slot, so those numbers live only here.

User conventions (2026-11-09): plate-loaded machines are logged as **total
plates, bar excluded**. Hanging Leg Raise and Standing Calf Raises are done at
bodyweight (144).

Then merge, and the user runs `scripts/deploy.sh ship` (migrations 0040 and 0041).

## ✅ READY TO MERGE (2026-11-07): gym ideas from openGym, branch `gym-opengym-ideas`

128–131 are shipped on the branch (12 commits). `scripts/check.sh`: ruff, pytest
4109 + the known xfail, tsc and oxlint all pass; the privacy scan fails only on the
200 older `main` commits never pushed (`--upstream main` is clean). **Waiting on the
user** to merge; then `scripts/deploy.sh ship` brings in migration `0040`.

The user compared [openGym](https://github.com/DuarteSantos8/openGym) with
our training module and chose to **borrow ideas, not replace it**. Tickets
128–136 are filed in `updates/backlog/`. The user decided **129 = automatic**:
the next Session opens at the computed load, and a hand edit still wins.

| # | Ticket | State |
|---|---|---|
| 128 | bug: a Session cut short still earns a load jump | ✅ shipped on the branch |
| 129 | the earned load opens the next Session | ✅ shipped on the branch (migration 0040) |
| 130 | rest timer between sets | ✅ shipped on the branch |
| 131 | warm-up ramp from the working load | ✅ shipped on the branch |
| 132 | plate math | deferred: no barbell in the Program |
| 133–136 | deload weight, best on receipt, backup per Slot, days since trained | later |

Flow: spec in the ticket → Haiku implements → Sonnet validates → mutation
proof checked by the orchestrator, one ticket at a time.

## ✅ MERGED (2026-11-06): 127, a frozen day excused the whole week — run `scripts/deploy.sh ship`

A freeze now excuses a period only when it covers every day of it; a weekly
or monthly item is let off on its own via its `⋯` "Freeze this week". No
migration, no versioning: the live DB's single freeze (11-05) sits in open
periods, and a copy of the live DB shows every closed verdict unchanged.
Details: [updates/shipped/127-…](updates/shipped/127-bug-a-frozen-day-excused-the-whole-week.md).
The ticket 74 decision docs were committed alongside it.

## ✅ SHIPPED TO MAIN (2026-11-07): ticket 74, the classifier sees open Tasks

[updates/shipped/74-…](updates/shipped/74-design-the-classifier-cannot-see-your-open-tasks.md)
holds the decisions, what was built and the proof: 32 tests, 11/11 mutants
caught, and a live-model run where every measured phrasing gets a ✅ and
every new-to-do phrasing is captured with the `dup:` button. No migration.
**You run `scripts/deploy.sh ship`** to make it live; the bot restarts with it.

Next decision tickets after 74: 125, 84, 94, 46; the CLAUDE.md gaps
(Inbox retry → Telegram, notifier dedupe, motivation `tags`); 121
(publishing; grill before any push).

## ✅ SHIPPED (2026-11-04): Batch 1. The 114 repair is applied live (items 9, 10, 12; backup in `~/LifeView-backups/`)

- **114:** completion dates were already Pacific. The live bug was
  `due_date_set_at` and the first `effective_from` being written with SQLite
  UTC `'now'`. A Task captured after 5pm and completed the next day therefore
  earned 0 XP (LVTM-0013 D5 needs set_at < completed_on). Fixed, with an
  enforcer in `tests/test_clock_reads.py` and a row in CLAUDE.md.
  **Repair pending the user's decision:** 3 live candidates (item ids 9, 10,
  12), found by a read-only scan. That is an upper bound.
- **Task → Goal linking** from the Goal block (Today's Task rows have no `⋯`).
- **115:** already fixed in `833b862`, so the ticket was moved.
  **123:** shipped in `1e59a6a`, so the ticket was moved.
- **verify-lifeview:** maintained; the outcome was "changed". The feature
  map was rewritten for Areas/Today/Growth, 3 journeys were fixed, and
  `dusk-shell-growth.mjs` was added.
- **My fix:** `/areas/9999` showed "Area 9999" over empty sections. It now
  shows "No such Area", covered by an e2e test.
- **Checks:** pytest 4028 passed; Playwright 803 passed / 4 skipped.

## ✅ MERGED (2026-11-04): streaks, shields, freeze, linking — run `scripts/deploy.sh ship`

Branch `streaks-shields-linking`, uncommitted. The user picked the B+A mix
(ring on Today, chip on dense rows), Freeze behind `⋯`, and an Area-scoped
"Last 30 days".

Server changes:
- `next_shield_at`, `prev_shield_at` and `shield_cap` on the streak panel.
- `POST /goals/{id}/links` and `DELETE /goals/{id}/links/{kind}/{id}`.
  Unlinking soft-deletes; a duplicate link is 409; `entity_kind` is
  whitelisted to habit/allowance.
- `/widgets/heatmap` honours a single `area_id`.

⚠️ **Migration `0039_goal_link_soft_delete.sql`.** It adds `deleted_at`, makes
the unique index partial on live rows, and adds the `goal_link_live` view.
It was verified against a copy of the live DB: schema 38 → 39, and the 1
existing link stays live. It is append-only from its first ship.

Checks: pytest 4009 passed; Playwright 797 passed / 4 skipped (full run,
re-run by me). Every rule has a mutation proof.

My fix on top: a never-used "Anytime" had shown a big card reading "Nothing
here yet / Nothing here yet."; it is now a quiet line.

**Shield announcement (the user chose option 1).** `shields_held` folds
CLOSED periods only, so a Shield is announced the period AFTER it was
earned. `FoldResult.shield_earned_by_last_period`, read through
`core/shield_announcement.py`, feeds the panel's `shield_earned_at`. The
ring/chip then shows `data-new` and the sheet says "New Shield, earned at
N when the last day closed". It is derived, stores no "seen" flag, and
clears itself after one period. The tick-driven toast and its arming were
deleted, because they could never fire in the live app. Proved with
mutations (core and UI), and in the real app with 10 days ending yesterday.

### Earlier: the brainstorm

Shipped first: `0bf7b5e` (month chart) and `a18e136` (Areas), both merged to
`main`. Prototype:
[`prototypes/25-streaks-shields-freeze-linking.html`](./prototypes/25-streaks-shields-freeze-linking.html).

The streak treatment is waiting on the user's pick:
- A chip: a flame and the count in one pill, with held Shields as pips.
- B ring: the arc fills toward the next Shield milestone.
- C quiet: the number only.

Agreed constraints:
- Shield and Freeze are neutral ink, never a new hue (LVTM-0036).
- `next_shield_at` comes from the server and is never re-derived in the client.
- The row's freeze moves behind `⋯`, but ticket 98's count must stay visible:
  it shows on the action, and on the row once it passes the threshold.
- Linking is a web sheet (LVTM-0009) reached from the Goal block and from a
  row's `⋯`.

Open: whether the Area page's "Last 30 days" should become Area-scoped. The
old reason it could not ("core has no per-Area cut") stopped being true when
`heatmap.py` gained `area_id`.

## ⏩ IN FLIGHT (2026-11-03): Growth month-by-month as a bar chart; Areas/Measured audit

- **Chart:** the user picked **diverging** from [`prototypes/23-month-by-month-chart.html`](./prototypes/23-month-by-month-chart.html).
  Stacked was rejected because it misreports any month that loses more than it
  earns. Three views: Growth (net), Earned & lost, Lost. The strip scrolls
  sideways with one y-scale across all months, and tapping a month shows the
  per-Area detail. Earned is `growth_xp − lost_xp`, derived at render. Nothing
  is summed across months (LVTM-0012). Chart tokens: light `#c9690c`/`#b81d2a`,
  dark `#cf801e`/`#d9437f`, validated with the dataviz `validate_palette.js`.
  Being built on branch `growth-month-chart`.
- **Audit result:** the server's Measured arithmetic is correct. The Area page
  chart shows it wrong, because `MeasureChart` never receives `current_value`,
  `progress` or `measure_kind` (`AreaPage.tsx:296`):
  - the headline is the last bucket's mean, so weight reads 182.5 instead of
    182.1, and Bench at M reads 203.6 instead of 210.0;
  - the delta runs from the first bucket, not from the start value;
  - `sum` goals are averaged, so a 700 min goal reads "28 min";
  - the x axis is index-spaced, so a 13-day gap draws as one step.

  Also found: Goals are listed under both Goals and Measured, and Allowances
  under both Allowances and Discipline; streak capsules read as "0000";
  Discipline's name wraps letter by letter on the phone; the Allowance copy
  ("day/max") is cryptic; the hub is thin; the Mac page is one column.
- **Areas rebuild (approved by the user 2026-11-03)**, per
  [`prototypes/24-area-page-and-hub.html`](./prototypes/24-area-page-and-hub.html):
  - One block per Goal: server current value, change since start, progress
    "x of y" plus %, the chart (time-spaced; `sum` drawn as a running total),
    then "What serves it" holding the linked Habits/Allowances, which appear
    nowhere else on the page (LVTM-0019).
  - Loose Habits and Allowances (not linked to a Goal) get their own lists.
    An Allowance is one row: gauge plus wording like "1,650 left · 550 of
    2,200 logged".
  - Streak strips become micro-columns.
  - D/W/M targets are at least 40×32, and the grain never changes the headline.
  - The hub gets per-Area summary rows (icon, summary line, week dots, streak
    note) from one request, with every figure in `.num`.
  - The Mac gets two columns.

  **Built and verified (2026-11-03, uncommitted, on branch
  `growth-month-chart`, next to the chart).** Checks: ruff clean; pytest
  3968 passed; Playwright 746 passed / 4 skipped, which I re-ran after the
  snapshot regeneration. Each of B1–B7, plus "a linked item renders once",
  has a regression test, and each test was shown to fail when its fix is
  reverted. The real app's headline/delta/progress match hand arithmetic
  at D, W and M. New endpoint: `GET /areas/summary` (`core/area_summary.py`).
  It composes existing folds and stores nothing; `core/economy/heatmap.py`
  gained an optional `area_id`, and existing callers are unchanged.
  **Open product gap:** nothing in the web or bot links a Habit or Allowance
  to a Goal; only `core.goal_progress.link_to_goal` does. The live DB has
  8 Goals and 1 link, so most "What serves it" lists will be empty until a
  linking form exists. It belongs on the web (LVTM-0009: configuration).
  The Area page's "Last 30 days" heatmap is still all-Areas
  (`/widgets/heatmap` ignores `area_id` by design).

## ⏩ IN FLIGHT (2026-11-03): UI refresh — Dusk glass (C) built, awaiting commit OK

Branch `ui-dusk-glass`, uncommitted. Decision: [LVTM-0036](./docs/adr/0036-the-visual-language-is-dusk-glass.md).

| Unit | Status | Proof |
|---|---|---|
| 1 tokens, ground, fonts, ADR | done | tokens re-measured ≥5:1 on worst glass composite; tour screenshots |
| 2 two-line gauge | done | bar 221px wide at 390 (was 0) |
| 3 shell: glass tab bar / Mac sidebar, theme toggle moved | done | active tab solid amber both themes; content clears bar (543 < 582) |
| 4 Today: panels, ring, ticks, quiet empties, Mac columns | done | pop+burst on a real tick, none on load or reload; e2e 647 pass (agent-reported, axe incl.) |
| 5 Growth: panels, XP numeral, sliding range, circle marks, Mac columns | done | six mark shapes distinct (shape-signature e2e + screenshot) |
| 6 Area, Inbox, forms, sheets, training | done | sheet made opaque after glass let rows read through fields; `sheet on top` at Cancel |
| checks | done | ruff, pytest 3962, tsc, oxlint, Playwright 647 pass / 4 skip (chromium+webkit, axe incl.). Privacy scan fails only on the pre-existing 31 names in old unpushed commit messages |

Not yet observed: the training session screen with a seeded Program, Inbox with queued items, and real-iPhone blur on the tab bar (headless shows none).
To go live: commit on `ui-dusk-glass`, merge to `main`, `scripts/deploy.sh ship`.

### Original pick notes

Ask: make the UI "cleaner, smoother, more modern, more fun" on phone and Mac
without losing any rule. pstack **Prototype** playbook. Throwaway prototype:
[`prototypes/22-ui-refresh-directions.html`](./prototypes/22-ui-refresh-directions.html)
(also published as a private artifact). Three directions, same markup: **A
Softened** (LVTM-0028 palette + faces, grouped surfaces, motion), **B Sticker**
(ink outlines, hard offset shadows, Bricolage), **C Dusk glass** (ambient
gradient, frosted panels, Manrope).

What the baseline screenshots showed (verify-lifeview, seeded 3 weeks):
- Mac renders the phone column floating in grey. There is no desktop layout.
- **Bug:** on a 390px phone the Calories gauge bar is 0px wide.
  `.gauge-row__bar` is `flex:1; min-width:0` beside six fixed siblings
  (`gauge-row.css`, `layout.css` ~L625). Every direction fixes it the same
  way: a two-line gauge (name and figure, then a full-width bar).
- Stacked all-caps mono eyebrows, stranded `Auto`/`Freeze today` header
  controls, a doubled empty-state sentence, and no feedback on a tick.

Shared across all three (not up for vote): day ring in the hero, the
two-line gauge, a floating icon tab bar (phone) or sidebar (Mac), a
two-column unbounded Mac layout, a spring tick with a small accent burst,
`prefers-reduced-motion` honoured, freeze and theme moved behind `⋯`.

⚠️ Any pick amends **LVTM-0028**. Grouped panels replace "type, hairline
rules and row rhythm", and B/C change both faces. Write the amending ADR
before code. Panels are unbounded groups, not tiles, so LVTM-0021 still holds.

Next, once picked: **Feature** in verifiable units. (1) tokens + the gauge
fix, (2) shell: tab bar + Mac sidebar/columns, (3) Today, (4) Growth,
(5) Area page/forms/sheets. Each unit gets a verify-lifeview screenshot at
390 and 1440 in both themes, plus axe contrast.

## ✅ SHIPPED (2026-11-02): 126 — repo layout improvements

All seven items in [126](./updates/shipped/126-design-repo-layout-improvements.md)
are done and live. The ticket's "Implementation log" lists each commit, its
proof and every deviation. The live app runs from `~/LifeView/app` and only
`scripts/deploy.sh ship` changes it. The working tree is clean: 124 landed
(`dcb02fb`), and that unblocked `core/economy/`.

## ⏩ IN FLIGHT (2026-11-01): `/correct` pass — make repeated mistakes impossible

pstack's `correct` playbook: mine fix commits for mistake classes (≥2
occurrences), fix each at the highest level that works (architecture >
types > lint > test > docs), prove every new check fails on a real past
mistake. Separate from 124's uncommitted work — touch none of its files.

| # | Class | Evidence | Level | Status |
|---|---|---|---|---|
| 1 | A write leaves other screens stale (hand-typed invalidation keys) | 73, 80, create-form found by verify-lifeview, `refreshEverythingADayTouches` misses keys | architecture: `web/src/lib/queryClient.ts` invalidates everything; 31 per-site calls deleted; guard test | **done** — journeys pass with it, fail without |
| 2 | UI calls a route the server doesn't have | 9 `NOT_YET_ON_SERVER` gaps, POST /entities (the "Habit never saved" bug) | test: `tests/test_web_api_contract.py` | **done** — flags all of them on fbbee7e^ |
| 3 | Dates read in the wrong timezone | 42, 56, and the API's `get_today` (still host-zone until today) | lint: ruff DTZ actually selected; `tests/test_clock_reads.py` bans inline `noqa: DTZ`; API + scripts moved to `today_pacific` | **done** — flags 42's exact lines |
| 4 | Checks exist but nothing runs them | 78 (29 red e2e), ruff never run (8 hits), no CI | `scripts/check.sh` + `.github/workflows/check.yml` | **done** locally; CI runs on next push |

Also fixed on the way: Today hid a due Task when no Habits/Allowances
existed (`CommitmentsByPeriod`); Playwright's preview built into the live
`web/dist` (now `dist-e2e/`). Filed: 125 (a late Entry lowers a shown
peak). Open: privacy scan fails on 31 names in unpushed commit messages
(121's territory); 124's month-by-month column test flakes ~1/8 under load.

Rule table: CLAUDE.md "Rules and what enforces them".

## ✅ SHIPPED (2026-11-02): 124 — Growth, month by month

[124](./updates/shipped/124-growth-month-by-month.md): XP, Lost and Forgone
per month, expandable per Area, on `Growth`. Built 10-25, but sat uncommitted
until 11-02. The 126 cutover exposed that, because the live app stopped
running uncommitted files. Landed and shipped to restore it.

## ⏩ RESUME HERE (2026-09-27)

**If you are a new session picking this up, read this section first and
nothing else until you have.**

### What is happening

**Nothing is in flight.** `updates/in-progress/` is empty. Most recently
shipped: **106 — the quote never got its slot** (`479a875`), on branch
`food-allowances-and-freeze`.

**A large new feature was designed on 2026-09-27 and is queued but unstarted:
the strength-training coach.** It arrived as the user's ask to bring backlog
tickets [70](./updates/backlog/70-design-a-fitness-coach-over-food-weight-and-workouts.md)
and [71](./updates/backlog/71-design-ingesting-a-workout-log-the-user-keeps-elsewhere.md)
to life, was grilled through `/grill-with-docs`, and produced **four ADRs
(LVTM-0032 … 0035) and seven tickets (107 … 113)**. 71 is resolved; 70 is
partly resolved with its food/weight half still gated on data. **No code has
been written.**

### The training feature, in one screen

The whole design turns on four decisions. Read the ADRs before any of the
tickets.

| ADR | The decision, in one line |
|---|---|
| [LVTM-0032](./docs/adr/0032-a-session-freezes-the-next-card-in-the-rotation.md) | A Program is a **ring of Cards** advanced by finishing a Session, never by the date; a Session **freezes** its Card's prescription, so **no version side-table is needed anywhere** |
| [LVTM-0033](./docs/adr/0033-progression-is-a-fold-not-a-coach.md) | **Every number you lift under is a fold**, not an LLM output. `coaching_note`'s stored-artifact exemption is for prose *because prose cannot be re-derived* — a weight can |
| [LVTM-0034](./docs/adr/0034-session-completeness-re-prices-the-habits-unit.md) | Session completeness **re-prices the Gym Habit's unit** (LVTM-0030's pattern), minting no new XP, so a bigger self-written card can never pay more |
| [LVTM-0035](./docs/adr/0035-the-volume-band-audits-the-program-it-never-generates-it.md) | Weekly sets per muscle is a fold **shown against a band**; nothing selects exercises for you, and **per-muscle MEV tables were deliberately not invented** |

### Build order, and it is not the ticket order

```
107  the workout log and the frozen Session   <-- START HERE, blocks everything
 |
 +-- 111  form, shown                (independent once 107 seeds the library)
 +-- 112  the ramp-in and the first Program
 |     |
 +-----+-- 108  double progression, computed
 |     |
 +-----+-- 110  coverage, audited
 |
 +-- 109  a graded gym session       <-- the ONLY economy change; read 0034 + 0030 first
       |
       +-- 113  the block review     <-- GATED on data, do not start
```

⚠️ **109 depends on ticket 59's `Fraction` change.** `Completeness` is `12/18`,
a `Fraction`, not a float. 59 is designed
([LVTM-0030](./docs/adr/0030-consistency-re-prices-the-unit.md)) and
agent-ready but **unshipped** — check its state before starting 109, and do not
introduce a float into the economy to get around it.

⚠️ **113 is gated and the gate is measured, not guessed.** As of 2026-09-27 the
live DB holds **16 weight readings over 17 days** against 70's gate of ≥ 21 over
≥ 28 days, and **zero** Sessions. Its refusal must name which series is short.

⚠️ **107 overturns 71's "an imported workout earns nothing."** That was right
for a spreadsheet row typed after the fact and wrong for a prescription written
in advance and graded against. The reasoning is in LVTM-0034; do not re-litigate
it from 71's prose, which is superseded.

### The backlog, right now

Fourteen tickets. **Seven are the new training feature (107–113)**, five of
which are ready-for-agent. **59 is still queued work** — designed 2026-09-19,
agent-ready, and now a dependency of 109. The rest are specs awaiting a
decision, gated on data, or observe-only.

⚠️ **59 changes `PricedEvent.xp` from `int` to `Fraction`**, which touches every
economy fold. It is mechanical but wide — not a first ticket to hand to a small
model without the ADR in context. Doing it **before** 109 is the cheap order.

⚠️ **94 is the other half of 58** and is deliberately *not* agent-ready: the
verbatim-capture log has four unresolved design questions. Since 58 shipped, a
`capture_id` FK would be a **second** `ALTER` pass over the same five tables — a
cost, not a blocker.

### Previously here (2026-09-19)

⚠️ **Ticket 58's mutation testing is worth reading before writing any tripwire
test.** The "nothing folds over `source`" test *passed against a real mutant* in
its first draft — it compared a `Level` that was `0` on both sides (the Level is
a stored high-water, LVTM-0027, so it does not re-derive and cannot catch a fold
that starts reading a column) and a heatmap range that missed the week-closing
day, and it missed two of the five tables outright. See
`updates/shipped/58-event-rows-record-their-surface.md`. **Tickets 107 and 109
both carry a test of exactly that shape** — read 58 first.

### Historical: the 35–44 backlog loop (2026-09-06)

A three-week synthetic user simulation (2026-09-07 → 2026-09-27) was run
against an isolated copy of the database. It produced **ten backlog
tickets, 35–44**, worked one at a time through the fixed loop below. That
loop is kept because it worked and is the shape to reuse.

### Ticket state

| # | Title | State |
|---|---|---|
| 35 | Deleted commitments fold forever | ✅ **shipped** (`d237b9f`) |
| 36 | A Reading silently rewrites a Goal | ✅ **shipped** (`8489f24`) |
| 37 | Streak receipt always one short | ✅ **shipped** (`8d7660a`) |
| 38 | Refusals leak row ids, questions name no candidates | ✅ **shipped** (`cc7bffd`) |
| 39 | A spend has nowhere to land | ✅ **shipped** (`bec6dba`) — config only, decision taken |
| 40 | Backfill receipt never names the day | ✅ **shipped** (`cc7bffd`, with 38) |
| 41 | A stated non-event is held as Unclassified | ✅ **shipped** (`92fed20`) |
| 42 | Bot reads the wall clock, not the Pacific boundary | ✅ **shipped** (`a04f7ec`) |
| 43 | One meal produces four receipts | ✅ **shipped** (`92fed20`, with 41) |
| 44 | Not-yet-started Allowance reports as absent | ✅ **shipped** (`a04f7ec`, with 42) |

**All ten tickets are shipped**, and a second full simulation was run
against the fixed code to verify them (2026-09-07). Result: **50 messages,
0 crashes, 0 unclassified**, every one answered.

That verification run earned its keep — it found three defects the unit
tests could not:

1. **The original 100%-classification bug in a new shape.** Ticket 41's
   own prompt change invited the model to explain itself, so replies
   became good JSON followed by a stray fence and a paragraph.
   `json.loads` failed exactly as it had on a leading fence and three of
   fifty messages became `Unclassified`. `_strip_json_fence` now extracts
   the first balanced JSON object (string-aware), so prose *around* the
   answer no longer costs the answer.
2. **The empty-operations escape hatch dropping real captures.** The same
   phrase classified two ways across days. `_handle_message` now holds the
   raw text anyway, so it is recoverable via `/retry`.
3. **A prompt that over-encouraged the empty answer**, turning ambiguous
   captures into "nothing to log". "Nothing happened" and "something
   happened but the target is unclear" are now separated explicitly.

Two residual findings are filed as **45** (a named weekday resolves a day
late) and **46** (classifier nondeterminism, now mitigated). Both are
classifier-reliability issues; neither corrupts data.

The loop below is kept because it worked and is the shape to reuse.

Tickets touching the same strings are worth speccing **together** -- 38
and 40 both rewrote the same receipt builders, and two agents editing
them in sequence would have collided for no benefit.

Both product decisions have been taken by the user (2026-09-06): a Habit
streak **counts today** once today's verdict is settled (37), and Dining
out gets **a second, USD Allowance** alongside its occurrence cap (39).

### Day-one feedback (2026-09-07), all shipped

Real use immediately found what two simulations had not — all of it in
the **web UI**, which the simulations never exercised:

- **47** — a gauge bar was `remaining/bound`, so an untouched calorie cap
  rendered *full* and drained as you ate. Now fills as you log; Caps turn
  `--bad` at the bound, Floors `--good` when met.
- **49** — the Inbox showed three Retry buttons and **no messages**.
  `.btn` is `width:100%`, so inside the flex row it took 436px of 446px
  and clipped the text to zero width. ⚠️ Nearly missed because a
  Playwright `innerText()` check returned the text — it is in the DOM,
  just invisible. **For a visual defect, assert geometry or look at the
  pixels.**
- **48** — Today now groups by day / week / month with Habits and
  Allowances together, and a weekly Habit shows `1/3 this week` instead
  of a demoralising `streak 0`.
- Statements of fact ("Bought a walking pad today") returned zero
  operations; ticket 41's empty-answer hatch was too wide. They are Notes.

⚠️ **The web UI is the untested surface.** Every simulation drove
`bot_ops` and `core` directly. If another verification pass is run,
drive the browser.

### Day-two feedback (2026-09-08), all shipped

Every one of these came from real use and none from a test:

- **60** — the economy priced *today* as a failure. Five Habits completed
  on the 7th showed `lost = -18 XP` on the 8th, charging streak breaks
  for a day not yet lived. 2893 tests passed against it.
- **61** — an ambiguous food name silently picked the **oldest** food,
  logging a chicken breast at 110 cal instead of 190, twice. The
  function's own docstring already promised it would ask.
- **62** — a "Nutrition logged today" view, one row per food with a
  quantity and totals, because a gauge total can never show you *which*
  row is wrong.
- **63** — the Area page asked for `window=30d` and rendered
  `current_streak ?? 0`, a field that window never sends. ⚠️ My first fix
  changed the API and a test correctly stopped it.

⚠️ **`?? 0` and `|| 0` are how a missing field becomes a wrong number.**
Twice now (56's growth total, 63's streaks) a fallback turned "no data"
into a confident figure. Prefer an em dash.

### Verification pass, four days of real use (2026-09-10)

Everything reconciles. `PRAGMA integrity_check` ok; zero FK violations,
orphan entries, negative amounts, future-dated rows or duplicate
completions. All 14 gauges and 15 habit streaks match `core`; growth /
forgone / lost match between API and core; day allowances recomputed
from raw SQL show 0 mismatches; the nutrition view equals the Calories
gauge exactly. Daily backups running. Three consecutive `all_satisfied`
days.

One finding: `goal_reading` was **empty** after four days of weigh-ins —
the Habit was a tick and nothing ever asked for the number, while the
Area page showed the Goal's *start value* as though it were a
measurement. Fixed in [65](./updates/shipped/65-feat-weight-tracking-and-the-measure-chart.md).

### ⚠️ A visual complaint needs a visual check

Twice now a UI defect survived because the *data* was verified and the
*pixels* were not:

- **49** — `innerText()` returned the Inbox's message text while it was
  clipped to 0px wide. "The text is in the DOM" is not "the user can see
  it".
- **66** — the heatmap fold returned the right state, so the panel was
  dismissed as "sparse with one day of data". It had in fact been
  invisible since it shipped: every cell rendered at a correct 29×29px
  with no background, because the server's `all_satisfied` matched no CSS
  rule keyed on the UI's `met`.

Screenshot it, or assert geometry and computed style. And note both bugs
were *type-clean*: 66's `HeatmapDay.state` was annotated as the UI's
vocabulary, which certified the mistake rather than catching it.

### The loop, exactly

Per ticket, in this order:

1. **Orchestrator (this session) reads the real code first**, then appends
   a normative `# Implementation spec` section to the ticket file with
   numbered decisions (D1, D2, …), an explicit **Tests** section, and an
   explicit **Out of scope**. Specs that skip reading the code produce
   plausible-but-wrong decisions — 34's rounding bug came from exactly
   that.
2. `git mv` the ticket `updates/backlog/` → `updates/in-progress/`.
3. **Commit the spec before dispatching anything.** A validator once ran
   `git checkout --` on uncommitted work and destroyed it.
4. **Implementer: a Haiku `general-purpose` agent.** Give it the ticket
   path, tell it the spec section is normative, and forbid: `git
   checkout/reset/restore/stash/revert`, touching any `*.db`, starting a
   server, and committing.
5. **Orchestrator verifies the implementer's claims itself.** Do not
   trust the report — see "Agents fabricate" below. Re-run the original
   reproduction, read the diff, run the suite.
6. **Commit the implementation.**
7. **Validator: one Sonnet `general-purpose` agent, adversarial framing**
   ("find what is wrong, not confirm it works"), given the commit SHA.
   ⚠️ **Never run two validators at once** — two of them once mutated the
   same file concurrently and produced 12 phantom failures.
8. **Orchestrator verifies the validator too** — spot-check its new tests
   actually catch the mutations it claims, and confirm
   `git diff <sha> -- core/` is empty so it left production untouched.
9. `git mv` to `updates/shipped/`, commit, next ticket.

### The standard every fix is held to

**A test that cannot fail is not coverage.** Reintroduce the bug, watch
the specific test fail, restore, watch it pass. Report the real output
both ways. This has caught, in this project: a test that passed the flag
it claimed to verify, a test asserting an identity it supplied itself,
and — in ticket 35 — a Task test that passed with the bug fully
reintroduced because the Task was not due on the day it checked.

Also mutate toward the **over-aggressive** fix, not only the absent one.
35's history-preservation guards only earned their keep against a naive
`deleted_at IS NULL`, which erases the past.

### ⚠️ Agents fabricate. Verify before you believe.

The first simulation agent reported "44 messages, 43 classified, 97.7%,
30 completions" with a per-habit breakdown. **None of it happened** — the
database it claimed to have filled had zero rows in every table and the
API log showed 13 read-only requests. The entire report was invented.

So: check the artifact, not the summary. Query the database, read the
diff, run the suite yourself. The simulation was ultimately re-run by the
orchestrator directly (see below), which is the reliable path.

### The simulation harness

Lives in the scratchpad, not the repo (it must never carry personal data
into git):

- `<scratchpad>/sim/drive.py` — sends a scripted three weeks of realistic
  messages through `bot_ops.dispatch.handle_inbound_text`, simulating a
  ✅ tap on every `PendingConfirmation`, logging to `run.jsonl`.
- Isolation: `sqlite3 lifeview.db "VACUUM INTO '<scratchpad>/sim/sim.db'"`
  — ⚠️ `VACUUM INTO`, never `cp`; WAL mode makes `cp` a stale copy.
- Run with `LVTM_DB_PATH` pointed at the copy. Load `.env` for the
  OpenRouter key: `set -a && . ./.env && set +a`.
- **Fingerprint the live DB before and after** (`md5 lifeview.db`,
  currently `25d328dc1808324633f6a2df9d48fd03`, 0 rows) and prove it
  unchanged. It has stayed untouched through everything so far.

### Standing constraint — privacy

There is a GitHub repo for this project that has not been pushed yet. The
user's actual habits, tasks, goals and balances must **never** reach it.
Before every commit, grep the diff for real config names and figures and
replace them with invented equivalents — this has already caught real
data twice (in `docs/manual/` and in tickets 36 and 38). `*.db` and
`.env` are gitignored; keep it that way.

## Where things stand (2026-09-06)

**Latest:** tickets [32](./updates/shipped/32-edit-any-field.md) (edit any
field) and [33](./updates/shipped/33-confirm-every-voice-write.md) (confirm
every voice write) shipped in `e4b378f`, specced and built from the two
backlog items raised while the base system was being populated. Both were
run implement → adversarially validate → fix → re-validate until their
gates were met, and **every fix was accepted only once reintroducing the
bug made a test fail**. That standard earned its keep: the first round of
33 passed 2713 tests while its central wiring was broken, and one "proof"
that Area re-filing moves historical XP turned out to assert an identity it
had supplied itself, on a fixture with no XP to move.

Two defects found by review rather than by use, both now closed: a second
write path (`edit_goal`) that silently invalidated the documented invariant
behind `progress`'s denominator — one PATCH would have 500'd the Growth
view, Area page and Goal block permanently — and a kind-keyed refusal
blacklist that let foreign fields through as `200 {"ok": true}` while
writing nothing.

Still open from those two: **32's Phase B, the web UI for editing.** The
routes and their refusals are now known-good, which was the precondition
for building the form; `PATCH` is currently reachable only by hand.

## Where things stood (2026-09-05)

All twenty-one wayfinder tickets closed the spec; all ten phase specs below
then shipped it (`updates/shipped/22`–`31`). The app is running — a Mac
standing in for the VPS ([docs/provisioning-guide-mac.md](./docs/provisioning-guide-mac.md)),
reachable only over Tailscale, bot and API under `launchd`.

Once it was actually running, a from-scratch audit re-checked every shipped
phase against its own spec, followed by an adversarial review of every fix
the audit produced. See `docs/history.md`'s "Post-launch stabilization" section
for the full list of what that found and closed — the short version: a
versioning bug that let re-dating a Task erase its own past, a shared
tie-break bug behind every version table, a negative-Entry-amount hole that
could manufacture budget, an orphaned-entity leak on a rejected Promote, a
frozen-keyboard focus trap, nine web-UI surfaces calling routes that were
never built (now all built, Sweep included), and voice capture — specified
back in ticket 04, never actually ported until now.

## Next

Nothing here is blocking; each is either a deliberate open decision or a
small, scoped follow-up.

### Documented-only, awaiting a decision (do not implement unprompted)

Six of the fourteen tickets in `updates/backlog/` are **specs, not queued
work** — each was raised by the user with an explicit "document it, don't
build it", or is gated on data that does not exist yet. **59 is no longer one
of them, and neither are 107–112**, all designed 2026-09-27 and ready to
build.

| # | Ticket | Gate |
|---|---|---|
| 46 | the same phrase classifies two ways | observe-only |
| 59 | sustained consistency earns no more than day one | ✅ **decided 2026-09-19 — [LVTM-0030](./docs/adr/0030-consistency-re-prices-the-unit.md), ready to build** |
| 69 | a daily calorie buffer for what never gets logged | user wants it **week of 2026-09-20** |
| 70 | a fitness coach over food, weight and workouts | ⚠️ **partly resolved 2026-09-27** — workout half carved into 113; food/weight half still **data**-gated, see below |
| 71 | ingesting a workout log kept elsewhere | ✅ **resolved 2026-09-27 — superseded by 107**; its premise inverted and its XP constraint was overturned |
| 74 | the classifier cannot see your open Tasks | shipped 2026-11-07 |
| 84 | freezing a day that has already closed | needs a decision; LVTM-0025 bears on it |
| 94 | a verbatim capture log | four open design questions (D1–D4) |
| **107** | **the workout log and the frozen Session** | ✅ **ready — build first, blocks 108–113** |
| **108** | **double progression, computed** | ✅ ready — needs 107 |
| **109** | **a graded gym session** | ✅ ready — needs 107, and ⚠️ **ticket 59's `Fraction`** |
| **110** | **coverage, audited** | ✅ ready — needs 107 |
| **111** | **form, shown** | ✅ ready — needs 107 |
| **112** | **the ramp-in and the first Program** | ✅ ready — needs 107 |
| 113 | the block review (the LLM coach) | **data** — 16 of 21 weigh-ins, 0 of 8 Sessions |

⚠️ **69 is overdue** (the user asked for it the week of 2026-09-20) and is the
only date-gated item on the list.

⚠️ **69 and 113 settle each other, and 113 must not ship first.** Logged
calories are systematically *under* actual intake, so a coach reasoning "you ate
1900 and did not lose weight, therefore maintenance is low" recommends cutting
food that is already under-eaten — harmful advice from good data, for a
structural reason. Either 69 lands first or 113's prompt must state that the
figure is a lower bound. Inverting it is the interesting version: **the gap
between the weight trend and logged intake estimates the buffer**, so the two
tickets can settle each other rather than both guessing 150.

✅ **58 shipped 2026-09-19** and is no longer on this table. It was
originally filed bundled with 94; triage split them because one was a
nullable column with an obvious value at 16 call sites and the other is
a new table with an unsettled shape.

⚠️ **69, 70 and 71 settle each other and should be read together.** 69's
buffer size is a guess (150 cal) that 70 could *derive* from weight trend
vs. logged intake; 70's advice is actively harmful without 69, because
logged calories are biased **low** in one direction (nobody logs cooking
oil), so a coach reasoning "ate 1900, didn't lose weight" will recommend
cutting food that is already being under-eaten; and 71 is what gives 70
anything to say about training beyond *that* it happened.

⚠️ **70's real gate is data volume, not the calendar.** `goal_reading` held
**two** rows on 2026-09-12 — the weigh-in ask only shipped in ticket 65, so
the series starts 2026-09-11. A coach handed that reads a 2 lb one-day drop
as a trend. Ship it against a threshold (≥21 readings over ≥28 days) and
have it refuse, out loud, below that.

- ✅ **Done 2026-09-05: the bot can create commitments**
  ([LVTM-0029](./docs/adr/0029-the-bot-may-create-a-commitment-behind-a-confirmation-gate.md),
  amending LVTM-0009). *"Add a 3x-a-week gym habit under fitness"* now
  proposes it with every permanent field spelled out, and creates it on a
  ✅ tap. This also removed the reason to fix the old promote deep-link,
  which pointed at a form via a bare relative path the bot could not
  build a real URL for.

- **Wire the Inbox's Retry button to Telegram.** `POST /unclassified/{id}/retry`
  501s today because re-classification needs an OpenRouter call, and only
  `bot.py` makes those ([LVTM-0009](./docs/adr/0009-bot-records-events-web-configures.md)).
  The fix is a bridge-back-to-Telegram affordance, mirroring what ticket 18
  already does for an un-previewable Motivation clip — not a second
  classifier call site in the API process.
- **Build 32's Phase B: the web UI for editing.** Deliberately deferred
  until the contract was settled — a half-built form over an unsettled set
  of refusals is the worse order. Each refusal already returns the reason
  *and* the real verb, so the form's job is largely to render those rather
  than to re-derive which fields are editable.
- **Give Motivation curation a real `tags` column.** `GET /motivation`
  returns `tags: []` honestly today; there's no schema to back a real value
  yet. ⚠️ The other half of this item is now done — ticket 32 added
  `core.motivation.edit_motivation`, so the text/caption `PATCH` no longer
  writes inline SQL from the route.
- **Decide the notifier's partial-send tradeoff.** Check-in dedupe currently
  records a candidate as sent *before* its Telegram bubble confirms, so a
  failed send can lose a once-ever question (e.g. a Backfill prompt)
  rather than risk sending it twice. Both failure modes have a real cost;
  picking one is a product call, not an engineering one.
- **Reassess Sweep's candidate matching once it's actually been used.**
  Label-substring matching is deliberately loose (see `core/sweep.py`'s own
  docstring) — per-item opt-in selection is what makes that safe today, but
  if it proves too noisy in practice a sharper matcher is worth revisiting.
- **Split the files still over the 300-line convention.** Now **seven**,
  not five: `bot.py` (457), `core/items.py` (383),
  `core/allowance_log.py` (364), `core/habit_log.py` (332),
  `core/entries.py` (315), `core/sweep.py` (301) and `scripts/goals.py`
  (301) — the last three crossed the line since this item was written.
  The rule is: next time one is touched for an unrelated reason, rather
  than as a standalone refactor.

  ⚠️ **Ticket 58 touched four of them and did not split any**, so the
  rule was not applied and this is the deliberate reason. 58's edit was
  one import, one signature and one INSERT column list per file — a
  mechanical change that conveys none of the understanding a good split
  of correctness-critical fold code needs, and CLAUDE.md's own note
  already says these are "flagged, not split" because "the
  correctness-critical code in them is not obviously improved by a
  forced split right now." Treat "touched" as meaning *worked in*, not
  *edited by one line*; a split of `core/habit_log.py` or
  `core/items.py` deserves its own ticket and its own adversarial
  review, not a ride-along on an unrelated change. (Tickets 32/33 followed
  exactly that rule for the files they *did* touch: `bot_ops/execute.py`
  314→211, `core/goals.py` 327→246, `api_routes/versions.py` 372→276,
  splitting into modules that follow the existing `*_edit.py` /
  `execute_*.py` idioms rather than inventing a new one.)

## Build order (historical — all ten phases shipped)

Each phase was sized for one worker-agent session, wired in a linear chain
with a validation gate between each; a phase didn't start until the
previous phase's gate passed. Kept here as a map of what shipped where.

| # | Phase | Spec |
|---|---|---|
| 1 | Foundation — schema, units, periods, Areas, backups | [22](./updates/shipped/22-spec-foundation-schema-units-periods.md) |
| 2 | Capture — Items, Promote, the drain queues | [23](./updates/shipped/23-spec-capture-items-promote-unsorted.md) |
| 3 | ⚠️ Commitments & the period fold — *the correctness heart* | [24](./updates/shipped/24-spec-commitments-and-the-period-fold.md) |
| 4 | Goals, Readings & the progress ladder | [25](./updates/shipped/25-spec-goals-and-measured-readings.md) |
| 5 | The economy — XP as a fold, and the Mark | [26](./updates/shipped/26-spec-the-economy-xp-as-a-fold.md) |
| 6 | The HTTP API & the view grammar | [27](./updates/shipped/27-spec-http-api-and-view-grammar.md) |
| 7 | The web UI — shell, Today, Growth, Areas, forms | [28](./updates/shipped/28-spec-web-ui-shell-today-growth-areas.md) |
| 8 | The Telegram bot — classifier, operations, receipts | [29](./updates/shipped/29-spec-telegram-bot-classifier-and-operations.md) |
| 9 | The notifier — three pushes, Stake, Motivation | [30](./updates/shipped/30-spec-notifier-pushes-stake-motivation.md) |
| 10 | Cutover — setup, the 14-day dogfood, the flip | [31](./updates/shipped/31-spec-cutover-dogfood-and-flip.md) |

Phases 1–10 expanded ticket 08's single `T− BUILD FULL v1` box; everything
from `T−1` onward was already decided and carried into phase 10 — see
[docs/provisioning-guide-mac.md](./docs/provisioning-guide-mac.md) for the
Mac-as-VPS version of that runbook actually used.

**Test seams**, fixed once and used throughout: the **HTTP API** is the primary
seam (real temp SQLite, covering core, hand-written SQL and serialization);
the **`core/` folds** are tested as pure functions, where the correctness
density is highest and the combinations are unreachable over HTTP; the **bot**
is tested at the operation-list boundary with the model mocked; the
**frontend** is tested by widget behaviour plus Playwright visual regression.
2,656 Python tests and 177 Playwright tests (chromium) currently pass.

What **is** settled — as of [03 — Backend & data
architecture](./updates/shipped/03-backend-data-architecture.md), 2026-08-18
— is the shape of the thing that got built. Recording it here so the plan
has a skeleton to hang phases on.

## Target architecture

```
iPhone / Mac ──[Tailscale / WireGuard]── VPS (~$4-5/mo, always on)
                                          │
                                          ├── api.py    FastAPI: JSON API
                                          │              + static React build
                                          ├── bot.py    Telegram long-poll
                                          │              + scheduler/notifier
                                          └── core/     one implementation
                                               │         of every rule
                                               └── lifeview.db   SQLite (WAL)

zero public ports · no auth code · no Google dependency
```

`core/` layout as it actually shipped — no `ledger.py`: LVTM-0026 removed
the Ledger entirely, and the economy folds `entries`/`habit_log` directly:

```
core/
  db.py, units.py, periods.py, versions.py    foundation: connection/
                                               migrations, the Unit enum,
                                               period boundaries, resolve_as_of
  areas.py, items.py, promote.py              Areas, capture, Promote
  habits.py, habit_log.py                     Habit config + completions/pauses
  allowances.py, allowance_log.py             Allowance config + entries/pauses
  entries.py, task_due_dates.py               the Entry log, Task due-date versions
  goals.py, goal_readings.py, goal_progress.py,
  goal_extensions.py, goal_reviews.py,
  goal_overdue.py                             Goals, Readings, the ladder, overdue fold
  economy_*.py, xp_rates.py, heatmap.py       the XP fold (one module per
                                               entity kind) and its Mark
  repair_hooks.py, coaching_regen_queue.py    shared Correction/Backfill ->
                                               xp_high_water + regen-queue hooks
  motivation.py, unclassified.py,
  coaching_note.py                            Motivation library, held
                                               captures, the coaching archive
  sweep.py, sweep_apply.py                    the bulk re-tag preview/apply/undo
  pinning.py, views.py, backup.py             pin state, saved scopes, VACUUM INTO
```

## The five rules everything else follows from

1. **Nothing derived is stored.** Streaks, shields, `Remaining`, `Pace`, XP
   totals and even period outcomes are folded from append-only logs on every
   read. `best_streak` is the sole exception.
   → [LVTM-0006](./docs/adr/0006-nothing-derived-is-stored.md)
2. **No floats in amounts.** Integer counts of the unit's smallest
   increment; the `Unit` enum owns the scale.
   → [LVTM-0007](./docs/adr/0007-amounts-are-scaled-integers.md)
3. **Nothing is hard-deleted**, and ids never repeat
   (`INTEGER PRIMARY KEY AUTOINCREMENT`).
   → [LVTM-0002](./docs/adr/0002-stable-ids-and-soft-delete.md)
4. **Period alignment follows reconciliation** — anchored weeks for
   N-per-week Habits, calendar alignment for Allowances.
   → [LVTM-0008](./docs/adr/0008-period-alignment-follows-reconciliation.md)
5. **Zero public ports**, so there is no auth code to write — coupled to
   sharing being out of scope.
   → [LVTM-0005](./docs/adr/0005-single-vps-sqlite-tailscale.md)

## Known build order constraints

- The **schema** comes first; `bot.py`, `api.py` and every `core/` module
  write against it.
- **The database starts truly empty** — six seeded Areas plus `Unsorted`,
  nothing else. ⚠️ **There is no migration script and no import**
  ([08](./updates/shipped/08-migration-phased-cutover-plan.md) D1/D2,
  [LVTM-0016](./docs/adr/0016-the-new-system-starts-empty.md)). This deletes
  a whole workstream that earlier drafts of this file assumed.
- ⚠️ **Backups run from dogfood day one**, not from the flip — 03 D10's rule
  is *before the first write*, and under 08 D4 the dogfood window's data is
  kept rather than rehearsed.
- ⚠️ **The old Digest is silenced at dogfood start, not at the flip** — the
  new Check-in cannot be evaluated while a competing digest fires, and that
  evaluation is the entire purpose of the window.
- **Two bots on two tokens** — Telegram allows one long-poll consumer per
  token, so the old bot needs its own to stay alive.
- Task_IQ is **supervised and kept indefinitely** as a hot standby (08 D6/D7)
  — permanent, not "until each phase is trusted".

## Ongoing costs

| Item | Cost |
|---|---|
| VPS | ~$4–5/month |
| OpenRouter (classification) | ~$0.25–1/month (04 D9's mid-tier default) |
| Backups | $0 — pulled to the Mac |
