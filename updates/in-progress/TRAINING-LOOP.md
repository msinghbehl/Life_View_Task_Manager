# 🔁 TRAINING-LOOP — the strength-training coach build

**This file is the live trail and the handoff. A new session picks up here.**

Started: 2026-09-29 · Branch: `food-allowances-and-freeze`
Design commit: `698e4dc` (4 ADRs, 7 tickets, no code)
Baseline before any code: **3308 tests passing**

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

Last good count: **3308** · Last good commit: `698e4dc`

| # | Ticket | State | Tests | Commit |
|---|---|---|---|---|
| 107a | exercise library | ⏳ fix pass (validator: PASS WITH FINDINGS) | 3330 | — |
| 107b | Program/Card/Slot + Session/Set + the ring | ⬜ queued | — | — |
| 107c | API routes | ⬜ queued | — | — |
| 107d | `/train` web grid | ⬜ queued | — | — |
| 111 | form, shown | ⬜ queued | — | — |
| 112 | ramp-in + first Program | ⬜ queued | — | — |
| 108 | double progression, computed | ⬜ queued | — | — |
| 110 | coverage, audited | ⬜ queued | — | — |
| 59 | consistency re-prices the unit | ⬜ queued | — | — |
| 109 | a graded gym session | ⬜ queued | — | — |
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
- **Orchestrator decisions on 107a's open calls:** `0028` is frozen (see the
  hazard above) so all schema fixes go in `0029_training_exercise_fixes.sql`,
  which drops the dead `ix_exercise_slug` and adds
  `UNIQUE (exercise_id, muscle)` on `exercise_muscle` so M-f becomes
  structurally impossible rather than merely fixed. On a dual-role muscle,
  **primary wins.**
