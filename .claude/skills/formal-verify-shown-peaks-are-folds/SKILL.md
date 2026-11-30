---
name: formal-verify-shown-peaks-are-folds
description: Property-checks LVTM-0040's rule that a shown Best (Habit or Allowance) and the Level are folds of the log as it stands now, over Hypothesis-generated sequences of real core writes. Use when a change touches Entries, Completions, Allowance or Habit streaks/Best, the Level, the repair hooks (on_backfill/on_correction), the three dead columns (habit.best_streak, allowance.best_streak, economy_state.xp_high_water), or any new write path that can move a closed or open period.
---

# Formal check: a shown Best and the Level are the fold

**Property.** After every write, each Allowance's and each Habit's shown Best equals its pure fold recomputed from the log, and the Level equals the curve of the pure positive-earn fold. Nothing derived is stored (LVTM-0040, which superseded LVTM-0027's stored high-water marks and amended LVTM-0025 and LVTM-0012).

**It replaces its opposite.** Until 2026-11-30 this check asserted LVTM-0025/0027's promise that only a Correction may lower a shown peak. It found that promise false (ticket 125: a late Entry that breaches a Cap lowers a Best and an XP peak you were already shown), and the user chose truth over the promise: *"Truth everywhere"*. The finding is now the rule, and the check guards it.

**Harm if broken.** A record that counts a day the log says you did not meet, or a Level propped up by a stored figure, or a figure that disagrees between two screens because one of them cached it.

**Tool: Hypothesis stateful testing on the real code.** No verifier runs on this Python and SQLite code, so this is not a proof. Hypothesis generates sequences of real `core` calls against a real migrated DB, shrinks any failure to the shortest sequence, and checks the invariant after every step. A pass covers the sequences it explored within the bounds below, not every possible history.

## Run it

```bash
.venv/bin/python -m pytest tests/formal/test_a_shown_peak_is_the_fold.py -q     # ~20s
```

Needs `hypothesis==6.140.2` (pinned in `pyproject.toml`'s `dev` extra: `.venv/bin/pip install -e '.[dev]'`).

An assertion `"Cap Best shown A, fold B"`, `"Habit Best shown ..."` or `"Level shown ..."` is a real violation: a read is not the fold. The message lists the shrunk steps in the code's words. Replay them by hand in a short script against a fresh `connect()` + `run_migrations()` DB before concluding.

## What it models (each step is one real call)

| Step | Code |
| --- | --- |
| log an Entry (1..20) on the Cap or the Floor, on any of the last 10 days | `core.entries.create_entry` (ordinary or Backfill) |
| void an Entry | `core.entries.void_entry` |
| tick the Habit on any of the last 10 days, or void a tick | `core.habit_log.log_completion` / `void_completion` |
| correct a bound | `core.allowances.correct_bound` |
| 1-3 days pass | the clock |
| **poison** the three dead columns with absurd values | raw SQL: nothing may read them |
| **invariant** | shown `allowance_log.best_streak`, `habit_log.best_streak`, `economy_level.level` equal their pure folds (`fold_period_outcomes` over `period_outcomes_for`, plus the Habit's settled open period; `level_curve_floor(round_xp(_all_time_positive_xp))`) |

Setup: one daily Cap of 10 and one daily Floor of 5 (COUNT), one daily Habit, from 2026-09-01; 300 examples x up to 30 steps.

## Mutants it must kill

Each was run on 2026-11-30 and failed the check: `max(stored, fold)` reinstated in `allowance_log.best_streak`, in `habit_log.best_streak`, or in `economy.level.level`; and `level` holding the highest figure it has returned (a skipped re-fold). The poison rule is what lets a stored read fail: without it a never-written column reads 0 and the mutant looks harmless.

## Coverage record

- **Covers:** `core/entries.py`, `core/habit_log.py`, `core/allowance_log.py` (`best_streak`, `period_outcomes_for`), `core/allowances.py` (`correct_bound`), `core/economy/level.py`, `core/repair_hooks.py`, `core/period_outcomes.py`, and the XP fold they read.
- The sync commit is the one that landed ticket 125: `git log --format=%h -1 -- tests/formal/test_a_shown_peak_is_the_fold.py`. To see whether the check needs another look: `git diff <that sha> -- <covered files>`.

## Not covered

- WEEK/MONTH Allowance periods, multi-Allowance Entries, Pauses, `supersede_bound`, `correct_schedule`, Goals/Tasks/Sessions, and the bot/API layers above `core`. Every one reaches the same reads. Add a rule to the machine before claiming any is covered.
- The Level is an integer floor of the XP fold, coarser than the figure the property compares at the XP level. `tests/test_125_shown_records_are_folds.py` pins exact XP numbers.
- The static half lives elsewhere: `tests/test_dead_columns_unused.py` fails if any runtime SQL names a dead column.
