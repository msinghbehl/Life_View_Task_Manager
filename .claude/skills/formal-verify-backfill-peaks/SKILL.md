---
name: formal-verify-backfill-peaks
description: Property-checks LVTM-0025/0027's promise that only a Correction may lower a shown peak (an Allowance's Best and the XP peak behind the Level), over Hypothesis-generated sequences of real core writes. Use when a change touches Entries, Allowance streaks/Best, xp_high_water/Level, the repair hooks (on_backfill/on_correction), or any new write path that can move a closed period.
---

# Formal check: a Backfill never lowers a peak

**Property.** An Allowance's Best and the XP peak behind the Level, as shown to the user, never fall except on a Correction (voiding an Entry or Completion, `correct_bound`, `correct_schedule`).

**Harm if broken.** Logging honestly costs you. Typing in yesterday's forgotten snack lowers a record you were already shown, which is what LVTM-0025 forbids ("late logging must always be safe, or the logs stop being honest").

**Tool: Hypothesis stateful testing on the real code.** No verifier runs on this Python and SQLite code, so this is not a proof. Hypothesis generates sequences of real `core` calls against a real migrated DB, shrinks any failure to the shortest sequence, and checks the shown peaks after every step. A pass covers the sequences it explored within the bounds below, not every possible history.

## Run it

```bash
.venv/bin/python -m pytest tests/formal -q                 # ~1-15s
.venv/bin/python -m pytest tests/formal -q --runxfail      # show the open finding's counterexample
```

Needs `hypothesis==6.140.2` (pinned in `pyproject.toml`'s `dev` extra: `.venv/bin/pip install -e '.[dev]'`).

**Read the result:**
- `1 xfailed` means the known finding (below) still reproduces. That is the expected state until it's fixed.
- `XPASS(strict)`, which fails the run, means the finding no longer reproduces. If you meant to fix it, delete the `pytest.mark.xfail(...)` wrapper at the bottom of the test file so the check guards the fix from now on. If you did not mean to fix it, find out what changed before celebrating.
- An assertion `"<peak> fell from A to B on a non-Correction step"` (once the mark is gone) is a real violation. The message lists the shrunk steps in the code's words, for example `[today 2026-09-02] log 11 Snacks (Cap 10/day) for 2026-09-01`.

**Real bug or modelling error?** Replay the listed steps by hand in a short script against a fresh `connect()` + `run_migrations()` DB using the same `core` calls, then read `allowance_log.best_streak` and `economy_level.level` before and after. If the hand replay also falls, the bug is real. If it doesn't, the model has drifted from the code; see "Keeping it true" below.

## What it models (each step is one real call)

| Step | Code | Kind |
| --- | --- | --- |
| log an Entry `amount` ∈ 1..20 on one of the last 10 days | `core.entries.create_entry` | ordinary / Backfill |
| 1–3 days pass, nothing logged | (the clock: `today` advances) | ordinary |
| void an Entry | `core.entries.void_entry` | Correction, so the baseline resets |
| **shown** Best | `core.allowance_log.best_streak(conn, id, today)` = `max(stored, fold)` | read |
| **shown** XP peak | `max(economy_level.xp_high_water, round_xp(_all_time_positive_xp))`, the value `level()` floors | read |

The setup is one daily Cap of 10 COUNT starting 2026-09-01, with 300 examples × up to 30 steps.

## Coverage record

- **Covers:** `core/entries.py` (`create_entry`, `void_entry`), `core/allowance_log.py` (`best_streak`, `_advance_best_streak`, `_apply_correction_best_streak`, `period_outcomes_for`), `core/economy/level.py` (`xp_high_water`, `advance_xp_high_water`, `apply_correction_xp_high_water`, `_all_time_positive_xp`), `core/repair_hooks.py` (`on_backfill`, `on_correction`), `core/period_outcomes.py` (`fold_period_outcomes`), and the XP fold they read (`core/economy/fold.py`, `core/economy/price.py`, `core/economy/allowance_units.py`).
- **Sync commit: `63ca245`**, plus the uncommitted ticket-124 edits to `core/economy/fold.py` and `core/economy/price.py` that were in the tree on 2026-11-01. To see whether the check needs another look: `git diff 63ca245 -- <covered files>`. Move the sync commit forward only after you have confirmed that this page and the test still describe the code at the new commit.
- **Proven able to fail (2026-11-01).** With a candidate fix applied in a scratch copy, the check passed. Each of these breaks of that fixed copy then failed it: dropping the pre-write Best hold, dropping the pre-write XP hold, `best_streak` ignoring the stored column, `create_entry` routing through `_apply_correction_best_streak`, and `on_backfill` calling `apply_correction_xp_high_water`.

## Not covered

- **Habits.** A Habit's fold only grows under its non-Correction writes (a tick adds, and a Pause cannot start in the past), so the peak check there cannot fail. Five mutants of the Habit path all passed it, so it was dropped rather than kept as false coverage. Revisit if a Habit write path ever becomes able to *lower* the fold.
- Floors (a late Entry only helps a Floor), WEEK/MONTH periods, multi-Allowance Entries, Allowance Pauses, `correct_bound`/`supersede_bound`, Goals/Tasks/Sessions, and the bot/API layers above `core`. Every one of them reaches the same two stored columns through other writers. Add a rule to the machine before claiming any of them is covered.
- The Level itself (an integer floor of the XP peak) is coarser than what is checked. A fall in the XP peak may or may not cross a Level boundary.

## Open finding (2026-11-01)

**The stored peaks advance only on a write, and each write advances them from the fold *after* itself.** A day that closes under the Cap with nothing logged raises the *shown* Best and XP, healed on read by `max(stored, fold)`, but never persists them. A later Entry that turns that day into a Breach then lowers both. Hand-reproduced:

1. Log 3 Snacks each day from 2026-09-01 to 09-05 (Cap 10/day).
2. Morning of 09-06, nothing logged yet: **Best 5, XP peak 62** shown (stored: 4 and 51).
3. Log the forgotten 8 Snacks for 09-05 (a Backfill, 14 D1): **Best 4, XP peak 51.**

Hypothesis's shortest version is a single same-day step: on day one, the open Cap day's provisional XP (10) is shown, and logging 11 that day drops it to 0.

A fix proven in scratch only, not applied: at the top of `create_entry`, before the INSERT, call `_advance_best_streak` for each Allowance and `advance_xp_high_water`, so whatever is currently shown is persisted before the write can lower the fold. Whether the provisional XP of an *open* period should count as "shown" is a product call to settle first (ticket 37 deliberately shows the settled open period).

Keep this map current with `/maintain-formal-verification-skill`.
