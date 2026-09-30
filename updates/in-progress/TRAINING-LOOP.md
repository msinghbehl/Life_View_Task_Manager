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
| 107 | workout log + frozen Session | ⏳ **in progress** | — | — |
| 111 | form, shown | ⬜ queued | — | — |
| 112 | ramp-in + first Program | ⬜ queued | — | — |
| 108 | double progression, computed | ⬜ queued | — | — |
| 110 | coverage, audited | ⬜ queued | — | — |
| 59 | consistency re-prices the unit | ⬜ queued | — | — |
| 109 | a graded gym session | ⬜ queued | — | — |
| 69 | daily calorie buffer | ⬜ queued | — | — |
| 113 | the block review | ⬜ queued | — | — |

## Notes

_(appended per phase — read the row's note before resuming it)_

- **2026-09-29** — loop opened. Nothing built yet. Baseline 3308.
