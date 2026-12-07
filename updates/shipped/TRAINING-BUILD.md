# ✅ TRAINING BUILD — COMPLETE

The strength-training coach, designed 2026-09-27 and built 2026-09-29 → 10-03.
**All nine tickets shipped.** Final suite: **3837 Python tests**, live
`schema_version` **36**.

| # | Ticket | Commit |
|---|---|---|
| 107 | the workout log and the frozen Session | `e682ff1` `70ba3a3` `0d7dc1b` `941426c` |
| 108 | double progression, computed (+ the increment override) | `54133c4` `d12b061` |
| 111 | form, shown | `0758028` |
| 112 | the ramp-in and the first Program | `aa52545` `b8a90e1` |
| 110 | coverage, audited | `b8a90e1` |
| 59 | consistency re-prices the unit | `235334f` |
| 109 | a graded gym session | `2d6abeb` |
| 69 | the daily calorie buffer | `292fb51` |
| 113 | the block review (core + surface) | `8d31840` `a7907b3` |

**Four ADRs written** (LVTM-0032…0035), **LVTM-0035 amended twice** with the
code that implements it. Tickets 70 and 71 resolved.

## ⚠️ Live state the user must know

- **Grading starts 2026-10-12.** The Program was superseded off its
  installation date (2026-10-01) so no day is graded that the user did not
  choose. `program_active_version` carries three rows; the middle one wins the
  same-date tie by the documented `resolve_as_of` rule.
- **The Gym weight bump is HELD** at the user's request. `entity_weight` is
  empty, so Gym prices at `5 × DEFAULT_WEIGHT(2) = 10` XP. Weight 3 would be
  ×1.5, **not** ×3 — the ticket prose still says "defaults to 1" and is wrong.
- **The 150-calorie buffer is NOT fired.** Calories is allowance id 1:
  `python scripts/allowances.py buffer 1 --amount 150 --from <a future date>`.
  `allowance_buffer_version` has 0 rows, so nothing has changed yet.
- **113 refuses until roughly November**: `not enough data yet: 22 of 28 days
  of weigh-ins, 0 of 8 sessions`. By design.
- ⚠️ **Services run old code until restarted.** Migrations auto-apply but
  Python does not reload, so the gauge will not draw the buffer band and
  `/block-review` will 404 until `com.lifeview.api` and `com.lifeview.bot`
  restart.

## Open tickets this build created

- **114** — task completions are dated in **UTC** (`core/items.py:319`), so one
  logged after 17:00 Pacific records tomorrow. **Real live-data defect**,
  needs its blast radius established before any fix, because repairing a
  `completed_on` is a Correction that re-folds the economy.
- **115** — a visual test renders the current month against a fixed baseline,
  so it breaks on the 1st of every month.
- The `slot.increment` web surface, an `OPENROUTER_FITNESS_MODEL`, and the
  completion receipt's `· ×1.49` consistency suffix are all unbuilt and noted
  in their tickets.

## The lessons worth carrying forward

## How to resume, if you are a fresh session

1. Read this file's **Progress** table and find the first row that is not ✅.
2. Read that ticket in `updates/backlog/`, plus the ADRs it names.
3. Run `python -m pytest -q` and confirm the count matches **Last good count**
   below. If it does not, the previous phase did not finish cleanly — read
   **Notes** for that row before touching anything.
4. Continue the loop described below. Do not skip the validator.

## The loop

Per ticket, in order:

| role | who | does |
|---|---|---|
| orchestrator | the main session | picks the ticket, writes the worker brief, commits |
| worker | **Sonnet** subagent | implements TDD against the ticket's own Tests section |
| validator | **Opus** subagent | adversarial review: re-derives the ticket from the ADRs and tries to break the work, **including proving each regression test fails against a reintroduced bug** |

⚠️ The validator's job is not to agree. A phase is done only when the
validator has **verified the artifact**, not the worker's summary — a subagent
in this repo has previously invented a whole simulation with statistics.

⚠️ **A test that cannot fail is not coverage.** Every phase's regression tests
must be proven by mutation. Two traps already seen here: a test that passes the
flag it claims to verify, and a test asserting an identity it supplied itself.

## Build order

```
107  workout log + frozen Session     ← blocks everything
111  form, shown
112  ramp-in + first Program
108  double progression, computed
110  coverage, audited
 59  consistency re-prices the unit    ← PricedEvent.xp int -> Fraction
109  a graded gym session              ← needs 59; only economy change
 69  daily calorie buffer             ← user-requested BEFORE 113
113  the block review                 ← LLM coach; data-gated, refuses until met
```

Why 59 is in here: `Completeness` is `12/18`, a `Fraction`. 109 cannot land
without it and must not round to get around it.

Why 69 is before 113: logged calories are biased low, so a coach reasoning
"you ate 1900 and did not lose weight" recommends cutting food already being
under-eaten. 69 lands first or 113's prompt is wrong.

## Progress

Last good count: **3737** py · Last good commit: `b8a90e1` · live `schema_version` **34**

| # | Ticket | State | Tests | Commit |
|---|---|---|---|---|
| 107a | exercise library | ✅ **shipped** | 3351 | `e682ff1` |
| 107b | Program/Card/Slot + Session/Set + the ring | ✅ **shipped** | 3476 | `70ba3a3` |
| 107c | API routes | ✅ **shipped** | 3570 | `0d7dc1b` |
| 107d | `/train` web grid | ✅ **shipped — ticket 107 COMPLETE** | 3570 | `941426c` |
| 111 | form, shown | ✅ **shipped** | 3596 | `0758028` |
| 112a | inventory + seeded Program | ✅ **shipped** | 3596 | `aa52545` |
| 112b | unknown-load UX + ⊘ wiring | ✅ **shipped** | 3737 | `b8a90e1` |
| 108 | double progression, computed | ✅ **shipped** (+ `0033` increment override) | 3687 | `54133c4`, `d12b061` |
| 110 | coverage, audited | ✅ **shipped** | 3737 | `b8a90e1` |
| 59 | consistency re-prices the unit | ✅ **shipped** | 3686 | `235334f` |
| 109 | a graded gym session | 🛑 **BLOCKED — validator found 2 defects; fix pass killed by a rate limit** | 3769 | uncommitted |
| 69 | daily calorie buffer | ⬜ queued | — | — |
| 113 | the block review | ⬜ queued | — | — |

## ⚠️ STANDING HAZARD, discovered 2026-09-29 — read before writing any migration

**Writing a migration file is enough to apply it to the live database.** Both
`api.py` and `bot.py` call `run_migrations` unconditionally on startup and both
run under launchd (`com.lifeview.api`, `com.lifeview.bot`). So the moment a
`migrations/NNNN_*.sql` file exists on disk, the next service restart applies
it — **while it is still uncommitted and unreviewed.**

That is exactly what happened to `0028_training_exercise.sql`: written by the
107a worker, applied to the live `lifeview.db` at `2026-09-30T03:22:43Z` before
the validator had even read it. `schema_version` now holds 28 forever, so
`run_migrations` skips that file permanently.

**Consequence: a migration becomes frozen the instant it is applied.** Editing
the file afterwards changes nothing on the live database and silently diverges
the file from the schema it supposedly describes — the worst possible state,
because the file then lies.

**Therefore, for every remaining phase:**
1. Treat a migration as **append-only from the moment it is written**. Fix
   schema mistakes in the *next* numbered migration, never by editing.
2. Before committing a phase, check
   `sqlite3 "file:lifeview.db?mode=ro" "SELECT MAX(version) FROM schema_version;"`
   and record it in the Progress table. A version ahead of the committed
   migrations means the live DB is running unreviewed DDL.
3. A validator must verify the applied DDL still matches the file
   (`sqlite_master.sql` vs the migration), not just that the file is sound.

⚠️ This belongs in `CLAUDE.md` as a standing convention, not only here. Not
added unilaterally — it changes the repo's own instructions and is the user's
call.

## Notes

_(appended per phase — read the row's note before resuming it)_

- **2026-09-29** — loop opened. Baseline 3308.
- **2026-09-29, 107a** — worker implemented; suite 3330 (+22). Worker correctly
  caught an error in the ticket (12 equipment classes, not 13 — the orchestrator
  had counted the `None` bucket); ticket prose fixed. Opus validator returned
  **PASS WITH FINDINGS**: 5 of its 9 mutants **survived** the new suite, i.e. the
  behaviour was unguarded — the muscle-diff update branch, a hard-deleting
  importer, a soft-delete resurrection, the upfront-validation guarantee, and
  3 of 5 enum rejections. Plus one real defect (H2: a muscle-only rewrite
  reports `unchanged`) and one real data defect (M-f: 3 strength rows list a
  muscle as both primary AND secondary, which would inflate ticket 110's
  coverage numerator to 1.5 sets per logged set). Orchestrator verified H1, H2
  and M-f independently. Fix pass dispatched.
- **2026-09-29, 107a SHIPPED** (`e682ff1`). Suite **3351** (+43 from baseline).
  Fix pass closed all 13 findings; every new test proven to bite by its own
  mutation. Orchestrator independently re-verified: 584 added / 292 skipped,
  **1488** `exercise_muscle` rows (= 1491 − 3, the dual-role dedup), all three
  dual-role muscles stored `primary` only, re-import a true no-op with
  `sqlite_sequence` unmoved. **Live DB seeded**: 584 exercises, 1488 links.
  ⚠️ `0029` also auto-applied to the live DB before review (04:15Z) — the
  hazard above fired a second time in one session. Live schema matches `0029`
  exactly (`ix_exercise_slug` gone, `ux_exercise_muscle_one_role` present).
- **Orchestrator decisions on 107a's open calls:** `0028` is frozen (see the
  hazard above) so all schema fixes go in `0029_training_exercise_fixes.sql`,
  which drops the dead `ix_exercise_slug` and adds
  `UNIQUE (exercise_id, muscle)` on `exercise_muscle` so M-f becomes
  structurally impossible rather than merely fixed. On a dual-role muscle,
  **primary wins.**

- **2026-09-29, 107b** — worker implemented; suite **3428** (+77). `0030` applied
  cleanly and the live `sqlite_master` matches the file with **zero drift**.
  Opus validator ran **48 mutations** and found **11 genuine survivors** beyond
  the two the worker reported. Three HIGH, all reproduced by the orchestrator:
  - **H1** `set_no` duplicates after voiding a middle set — live set_nos come out
    `[1, 3, 3]`. ⚠️ **The correct fix survives the whole suite**, so the tests
    cannot tell the bug from the fix; that is the real defect. Fixed with
    `COALESCE(MAX(set_no),0)+1` over all rows + `UNIQUE(prescribed_set_id,
    set_no)` in `0031`.
  - **H2** `source` was never asserted — hardcoding it to `'bot'` in **both**
    event writers left all 3428 tests green. The tests checked the *signature*
    and never the *wiring*, which is the CLAUDE.md trap verbatim.
  - **H3** `program.active` is a latent history-rewriter. The migration reasoned
    "no fold reads it"; **ticket 109's own formula reads it** (`= 0  Session
    never opened, Program active`). Setting `active=False` in April would
    retroactively flip every un-Sessioned gym day in Jan–Mar from 0 to 1 —
    past Forgone XP vanishing, past Marks brightening. Needs
    `program_active_version` in `0031` and **must land before 109**.
  - **M1** one test was pure theatre: it monkeypatched `session_detail` and then
    called the monkeypatched name, so replacing the real function body with
    `raise AssertionError` still passed. Deleted.
  - Verified strongest: the freeze survived every attack (no `session → card`
    join exists anywhere), LVTM-0007 validation refuses `22.5`/`True`/`"225"`/
    `Decimal` on all three write paths, and `test_training_no_fold.py` genuinely
    avoids ticket 58's trap (real stakes: `earned_xp=30`, `forgone_xp=20`, and a
    week-closing day that really is weekday 6).
- **Orchestrator decisions on 107b's open calls:** `open_session` **refuses** a
  zero-Slot Card (rather than leaving 109 to special-case a zero denominator —
  the `goal_readings.progress` tripwire); `session_detail`'s `logged_sets` list
  **excludes** voided rows so one word means one thing; an empty `edit_*`
  **refuses** rather than silently writing nothing (107c would otherwise
  reproduce ticket 32's bug); **no re-date affordance** is added anywhere —
  re-dating a finished Session is a Correction and belongs to 109.

⚠️ **`0031` is required before ticket 109 can start.** If this loop is
interrupted between 107b and 109, that dependency is the one thing a fresh
session must not lose.

- **2026-09-29, 107b SHIPPED** (`70ba3a3`). Suite **3476**. All 14 findings
  closed, every new test proven to bite. ⚠️ While verifying the H3 fix the
  orchestrator found a **further** bug the validator had not: establishment
  dated `program_active_version` with SQL `strftime('now')`, which is **UTC**
  while every boundary here is Pacific — so a Program created after 17:00
  local established on *tomorrow* and `resolve_active_as_of(its own creation
  date)` raised. Fixed by injecting `today` (61 call sites), with a regression
  test anchored years in the past so it fails at any hour rather than only
  during the 7 hours the zones disagree.
- ⚠️ **Filed [114](../backlog/114-bug-a-task-completed-after-5pm-is-dated-tomorrow.md)**
  — the same UTC bug exists in **shipped** code at `core/items.py:319`, dating
  Task completions. Habits/Entries/Readings are safe (they take an injected
  `date`). NOT fixed here: it is outside ticket 107, and a fix moves history,
  so it needs its blast radius established first. This is a real live-data
  defect, not a theoretical one.

## ⚠️ 2026-09-30 — the loop was interrupted by a session rate limit

The 107c worker was terminated mid-phase by a **session limit** (HTTP 429,
"resets 1:10am America/Los_Angeles"), after writing the route modules but
**before writing their tests**. Worth recording how that presented, because
the handoff design assumed a warning that never came:

⚠️ **The limit was invisible in advance.** The orchestrator's own token budget
read ~14.86M of 15M — under 1% consumed — while the *session/rate* limit was
the binding constraint. Cumulative **subagent** usage (~1.4M tokens across six
passes) is what actually exhausted it. **Do not treat the token counter as a
proxy for headroom.** The mitigation that worked was not prediction, it was
committing at every phase boundary so the interruption cost one partial phase
and nothing else.

### Exactly what 107c left behind (uncommitted, on top of `26a52c3`)

```
 M api.py                                  router registration
 M tests/test_api_no_auth.py               route enumeration updated
?? api_routes/training_exercises.py        routes written
?? api_routes/training_programs.py         routes written
?? api_routes/training_sessions.py         routes written
?? api_routes/training_slots.py            routes written
?? tests/test_api_training_exercises.py    PARTIAL — 7 of its tests fail
```

Suite: **3479 passing, 7 failing.**

⚠️ **All 7 failures are one test-setup mistake, not route bugs.** The tests
hardcode `total == 584` and never seed the Exercise library, so they run
against an empty temp DB (`assert 0 == 584`, `len([]) == 0`). The sibling
tests that need no data — the off-list `muscle`/`equipment` 400s — **pass**,
which is the evidence the routes themselves work.

The fix is a seeding fixture: hand-build a handful of exercises for the
filtering/detail tests, and let **at most one** test assert against the real
vendored 584-row file (importing 584 rows per test is needless cost).

Still entirely missing: tests for programs, slots and sessions.

- **2026-09-30, 107c SHIPPED** (`0d7dc1b`). Suite **3570**. 24 routes; no
  migration, no new rule. Recovered cleanly from the rate-limit interruption:
  the 7 red tests were one setup mistake (asserting `total == 584` against the
  empty `conn` fixture), and the routes held up under every mutation.
  - Two mutations reproduced known bug classes live and are worth keeping in
    mind for 107d: removing `extra="forbid"` and PATCHing a foreign field
    **mixed with a legal one** returned `200 {"ok": true}` while silently
    dropping the foreign field and writing the legal one (ticket 32 verbatim);
    and an `int(...)` cast in a create route laundered `22.5` into `22` and
    `True` into `1`.
  - ⚠️ **A real bug was found in 107b's own core code**:
    `core.session_log.set_rir` guarded with a bare `rir not in (0, 1, 3)`, and
    since `True == 1` in Python a JSON `true` **passed** and stored as `1`.
    Ticket 108 sizes a load jump off RIR, so that would have put real weight
    on the bar for a reason nobody reported. Fixed, with the mutation proven.
    **Lesson for every remaining phase: a membership test is not a type
    guard.** `reps`/`load`/`position` all had the `isinstance(x, bool)` clause;
    one field had been missed.

- **2026-10-01, 107d SHIPPED** (`941426c`). **Ticket 107 is complete** — the
  library, the Program/Session model, the API and the grid all exist.
  - Orchestrator split `training.css` (386 lines) at the Sheets seam for the
    <300 convention, and re-ran the visual specs to prove the split changed
    no pixels.
  - ⚠️ An E2E failure was chased down and is **not ours**:
    `heatmap-greyscale.visual.spec.ts` renders the **current month**, so its
    September baseline fails from 1 October onward (3104 px, 6% — far too big
    to wave away as antialiasing, which is exactly why it cost time). Filed as
    [115](../backlog/115-bug-a-visual-test-breaks-on-the-first-of-every-month.md).
    **Note the pattern**: that is the *third* wall-clock bug this build has
    surfaced, after `program_active_version` establishing in UTC and
    `core/items.py:319` dating completions in UTC ([114](../backlog/114-bug-a-task-completed-after-5pm-is-dated-tomorrow.md)).
    When something fails oddly here, suspect the clock early.
  - ⚠️ **`/train` shows its empty state until a Program exists** (0 live
    today). Ticket **112** seeds one, which is why 112 now matters more than
    its queue position suggests — nothing is usable until it lands.

## ⚠️ Pre-work already done for ticket 112 (do not redo it)

Commit `30de3bb` put a **verified 27-slug table** into ticket 112 and recorded
that the obvious template **fails 112's own MEV test** (chest 9.0, quads 9.0,
glutes 7.5 — all below MEV 10). It also establishes that the LVTM-0035 band
must apply only to the **named primary trained groups**, because the dataset's
17 muscles include support muscles (forearms, neck, traps, lower back) that
would read "BELOW MV" forever. Read 112's "Pre-verified against the live
library" section before writing any of it.

## ⚠️ 2026-10-01 — parallel workers share ONE working tree

Three workers were run concurrently (108, 111, 59) with disjoint **file sets**.
That stops edit collisions but **does nothing about whole-tree git commands**:
one worker ran `git stash`, producing a stash that swept up all three workers'
uncommitted changes at once. It self-resolved when something popped it, and
nothing was lost — but only by luck.

**Fix for any future concurrency**: pass `isolation: "worktree"` on the Agent
call so each worker gets its own checkout. If that is unavailable: run one
worker at a time, or **commit each worker's output the moment it reports**,
using a selective `git add <its files>` so the in-flight work of the others is
not swept in. Tell workers explicitly not to run `git stash`/`checkout`/`reset`.

111 was committed this way (`0758028`) while 108 and 59 were still running.

- **2026-10-01, 112a SHIPPED** (`aa52545`). ⚠️ **The ticket's acceptance
  criterion was wrong and was corrected.** It demanded the seed clear MEV 10 on
  every banded muscle; tuning to that produced a **13-exercise, 35-set,
  80–115 minute** beginner session — roughly double the Fundamentals template
  this feature cites as its model. Two errors: it made the band **generate**
  the Program (precisely what LVTM-0035 forbids) and it held a beginner to a
  developed trainee's MEV. Corrected to **MV 6, nothing at zero**, plus a
  **session-length ceiling** (≤9 exercises, ≤27 sets per Card) so the target
  cannot be gamed by stacking accessories. Live DB seeded: 1 Program, 3 Cards,
  27 Slots. ⚠️ `0032` auto-applied before review — 5th time.
- **2026-10-01, 111 SHIPPED** (`0758028`). ⚠️ **Fixed a real bug shipped in
  107d**: `images_json` holds paths *relative to the upstream repo*, not URLs,
  so `src={exercise.images[0]}` would have 404'd on every exercise.
  `exerciseImageUrl()` is now the single resolver. Also: this repo has **no CSP
  at all** — when one is added, `img-src` needs `raw.githubusercontent.com`.

## ⚠️ 2026-10-02 — the session limit fired a SECOND time, mid-mutation

Two workers (110, 112b) were killed by a session rate limit while **running
mutation testing**. That is the dangerous moment: a worker interrupted between
*applying* a mutant and *reverting* it leaves the mutant in the code, and a
green suite would not necessarily reveal it.

**It was checked rather than assumed.** 110 had not started its mutations;
112b's next one (un-guarding the increment Save button) had not been applied —
confirmed by reading the guard directly. The only `Mutant:` string in the tree
is a docstring documenting what a test kills, which is this repo's convention.

⚠️ **Partial mutation evidence is recorded honestly in `b8a90e1`.** Two
mutations were re-run by hand (secondary weighting → 0, and the increment Save
guard) and both bit. The remainder of both tickets' mutation tables were never
run. The implementations and tests are complete and green; the *evidence* is
partial, and the commit says so rather than implying a full pass.

## ⚠️ The repo moved outside this session

`df6827a` ("removing a logged item removes all of it") was committed by the
user on 2026-10-02 from another session: migration **0034**, `entry.log_group`,
so one food capture's two or three Entry rows are voided together. It
renumbered its own migration `0028 → 0034` after colliding with this build,
and deleted `core/effort.py`'s duplicated curve because ticket 59 shipped
LVTM-0030. **Live `schema_version` is 34.** Nothing here conflicts with it, but
a fresh session should not assume this build owns every recent commit.

- **2026-10-01/02** — 108 (`54133c4`) + the `0033` per-Slot increment override
  (`d12b061`); 59 (`235334f`); 110 + 112b (`b8a90e1`).
  - ⚠️ **108 shipped functionally inert and had to be completed immediately**:
    progression resolved the load step from equipment class alone, so **17 of
    the 27 seeded Slots** (machine/cable/kettlebells) read `needs_increment`
    forever with no way to set one. The ticket had specified the override
    column; it did not exist.
  - ⚠️ **59 broke two things outside its file set**, because `Fraction` is not
    bindable by sqlite3: `core/sweep.py` (a real failing test) and
    `notifier_ops/period_close.py` (latent — no test exercises a nonzero-streak
    break through it). Both fixed. ⚠️ The orchestrator's own first fix shipped
    a `NameError` — the call site was patched but the import regex matched no
    line — caught by grepping its own change rather than trusting the edit.
  - **LVTM-0035 amended twice**, with the code implementing it: six dataset
    muscles are support muscles and are reported but `unbanded`; and MEV is a
    target to grow into, never a gate.

## 🛑 RESUME HERE — ticket 109 is implemented, validated, BLOCKED, and uncommitted

**Suite 3769 passing. 23 files changed, none committed.** The implementation is
sound in its core — an Opus validator ran **42 mutants (36 killed)** and
verified against the **real** database that the pricing maths, LVTM-0013's
mirror, and the "nothing pre-Program re-priced" invariant all hold. ⚠️ **Do not
disturb those.** Two reproduced defects block the commit.

### H1 — the Forgone headline is hijacked for an n_per_week week
`core/economy_explain.py:166-180`. The n_per_week FAILED branch books shortfall
units dated `period.end` (`core/economy_habit_units.py:263-268`); the new
Completeness block asks `habit_day_completeness` for that Sunday, gets `c == 0`,
and prints *"Session not logged for this gym day."* instead of *"{units}
required completions not logged for this period."* ⚠️ **The live Gym Habit IS
n_per_week**, so this is the dominant shape, not an edge case. Two missed gym
*visits* read as one unlogged Session, and `units=2` contradicts the headline's
own singular framing. Fix: fire the branch only for a day the fold actually
graded, never for a group dated at a period boundary.

### H2 — `void_session` has no repair hook and can RAISE XP
`core/sessions.py:179-196` + `DELETE /sessions/{id}`. It soft-deletes and
commits; `on_backfill` is imported but only `finish_session` uses it
(orchestrator confirmed by reading the function).
- Downward: a full-marks day goes `earned 10 → 0`, `ALL_SATISFIED → NONE_MET`,
  while `xp_high_water` stays **stale-high** and the coaching note is never
  queued.
- ⚠️ Upward — **the laundering path**: on a day the Program resolves
  **inactive**, `habit_day_completeness` returns 1 when no Session exists but
  grades normally when one does. So voiding a bad Session turns
  `earned 10/9, forgone 80/9, PARTIAL` into `earned 10, forgone [], ALL_SATISFIED`.
  **Delete the record of a bad session → full marks.** That is LVTM-0014's
  self-reported-magnitude loophole through the back door.
  ⚠️ The worker's "voiding only ever lowers" argument is **true of `void_set`**
  (brute-forced, zero violations) and **false of `void_session`**.
Fix: route `void_session` through `on_correction` with an injected `today`, and
close the inactive-day asymmetry so voiding can never raise anything.

### MEDIUM — each is a surviving mutant, each is one small test
- **M1** `core/economy_habit_units.py:265` — the Forgone twin's **date** is
  unasserted in the n_per_week branch (test 1 asserts it only where
  `period.end == day`, so it is vacuous there).
- **M3** `api_routes/training_sessions.py:228` and `:262` — replacing
  `today=today` with `date(1970,1,1)` in either route leaves the suite green.
  ⚠️ Not cosmetic: `apply_correction_xp_high_water` **overwrites**
  `xp_high_water`, so a wrong `today` would **zero the Level**.
- **M4** `core/session_correction.py:63` — the docstring's "only a VOIDED
  Session refuses this" guard has no test.
- **M2** `core/session_log.py:116` — `log_set` on a past-dated **open** Session
  raises a closed verdict with no `on_backfill`. Decide: wire it, or document
  why finish suffices.
- LOWs: a stale docstring at `tests/test_progression.py:489` reasoning from the
  premise 109 **reversed**; a dead pointer at `tests/test_training_no_fold.py:3-12`;
  a `0 == 0` assertion at `tests/test_session_completeness_economy.py:218`.

⚠️ `core/session_log.py` is at **299 lines** — anything added there must split.

## ✅ Live-data decisions already applied (2026-10-03) — do not redo

**Grading start moved, by the user's choice.** The Program went active
2026-10-01 only because that is when the seed script ran — not a decision the
user made — and the 10-01 Gym completion would have paid 0 XP and forgone a
unit when the week closed 10-05. Two rows **appended** (never an overwrite) to
`program_active_version`:

```
id=1  active=1  from 2026-10-01   (the seed's establishment)
id=2  active=0  from 2026-10-01   ← ties, wins by the documented tie-break
id=3  active=1  from 2026-10-12   ← grading begins, a Monday the user chose
```

Verified live: 10-01, 10-05 and 10-11 resolve **inactive**; 10-12 resolves
**active**. This uses `resolve_as_of`'s same-`effective_from` tie-break toward
the row supplied **last**, which is the repo's own documented mechanism.

**The Gym weight bump is HELD**, by the user's choice — revisit once there is
real Session data. `entity_weight` is still empty, so Gym prices at
`5 × DEFAULT_WEIGHT(2) = 10` XP.
⚠️ **The orchestrator previously told the user weight defaulted to 1** and that
3 would be a ×3 jump. It is `DEFAULT_WEIGHT = 2` (`core/xp_rates.py:62`), so
weight 3 is **×1.5**. Corrected with the user; the ticket's prose is still
wrong and says "defaults to 1".

⚠️ Also wrong in the 109 worker's report: it claimed Fitness holds 8 Habits. It
holds **4** (Walk 5,000+, Gym, Eat a salad, Log weight), so its Area-share
impact analysis is overstated. Measure the real chart; do not repeat the claim.
