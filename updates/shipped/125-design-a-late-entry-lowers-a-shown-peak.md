# 125 — Design: a late Entry lowers a Best and an XP peak you were already shown

Status: accepted 2026-11-30 (d67e9c3; verify-all PASS 44 at d67e9c3, .verify-runs/verify-all-2026-11-30T23-03-19Z.txt)
Raised by: the `formal-verify-backfill-peaks` property check, 2026-11-01

LVTM-0025 and LVTM-0027 promise that only a **Correction** may lower a
peak: *"Never let a backfill lower anything. Late logging must always be
safe."* For an Allowance's Best and the XP peak behind the Level, it can.

## What happens

The stored peaks (`allowance.best_streak`, `economy_state.xp_high_water`)
move only when something is written, and each write advances them from the
fold **after** itself (`core/entries.py::create_entry` →
`_advance_best_streak`, `on_backfill`). A Cap day that closes under bound
with nothing logged raises the **shown** Best and XP, because every read is
`max(stored, fold)`, but nothing ever stores it. A later Entry that turns
that day into a Breach (14 D1) then lowers both.

Reproduced by hand on a fresh DB:

1. Log 3 Snacks each day, 2026-09-01 to 09-05 (Cap 10/day).
2. Morning of 09-06, nothing logged yet: **Best 5, XP peak 62** shown
   (stored 4 and 51).
3. Log the forgotten 8 Snacks for 09-05: **Best 4, XP peak 51**.

That is LVTM-0025's own example ("logging yesterday's forgotten dinner
costs you a … record you actually earned"), one day deep.

## The decision needed first

Hypothesis's *shortest* counterexample is a same-day one: on day one the
open Cap day's provisional XP (10) is shown, and logging 11 that day drops
it to 0. Ticket 37 deliberately shows the settled open period. Is
provisional XP in an **open** period a peak the user "has been shown"?

- **Yes:** persist what is shown before every write.
- **No:** exclude open-period XP from `level()`'s fresh fold, and persist
  only closed-period peaks.

## A fix proven in scratch, not applied

At the top of `create_entry`, before the INSERT: `_advance_best_streak` for
each named Allowance and `advance_xp_high_water`. This persists whatever is
currently shown before the write can lower the fold. With it applied to a
scratch copy, the property check passed across 300 generated histories.
Five deliberate breaks of that fix (drop either hold, ignore the stored
Best on read, route the write or the backfill hook as a Correction) each
failed it.

When this ships, delete the `pytest.mark.xfail(strict=True, …)` wrapper at
the bottom of `tests/formal/test_backfill_never_lowers_a_peak.py`. Until
then that mark keeps the suite green and fails it the moment the finding
stops reproducing.

# Decision (2026-11-30)

The user, asked whether an open period's figure is a peak already shown:
*"I would prefer to show actual reality here, so if i log a late entry or
correct something that was added by mistake or not accurately on today, it
should adjust today and reflect the actual truth"*. Asked the same about a
closed day: **"Truth everywhere"**. Recorded as
[LVTM-0040](../../docs/adr/0040-every-record-is-the-truth-of-the-log.md),
which supersedes LVTM-0027 and amends LVTM-0025 and LVTM-0012. CLAUDE.md is
already amended. **The scratch fix above is the rejected option; do not
apply it.** The finding above is now the rule.

# Implementation spec

## Decisions

- **D1. A Best is the fold.** `core.habit_log.best_streak` and
  `core.allowance_log.best_streak` return the fold of the log as it stands
  (the same fold that today feeds `max(stored, fold)`, settled open period
  included as the log says it stands now), and nothing else. Delete
  `_advance_best_streak` and `_apply_correction_best_streak` in both modules
  and every call to them (`create_entry`, Completion log/void/correct,
  `habits.py`'s edit path, the Allowance edit path). Keep the invariant the
  old docstrings name: the shown current streak is never above the shown
  Best (it cannot be, when both are the same fold).
- **D2. The Level is the fold.** `core.economy.level.level` returns
  `level_curve_floor(round_xp(_all_time_positive_xp(...)))`. Delete
  `xp_high_water`, `advance_xp_high_water`, `apply_correction_xp_high_water`
  and `_set_xp_high_water`. `core.repair_hooks.on_backfill` /
  `on_correction` / `on_correction_range` keep everything else they do
  (coaching-note regeneration queue); if, with the XP hook gone, two of them
  become identical, merge them only if that leaves every call site reading
  as clearly as before. Positive earns only, as now: a loss never lowers
  the Level.
- **D3. Dead columns stay, untouched.** No migration. `habit.best_streak`,
  `allowance.best_streak`, `economy_state.xp_high_water` and the singleton
  `economy_state` row remain; both `best_streak` columns are
  `NOT NULL DEFAULT 0`, so drop them from `habits.py`'s and the Allowance
  INSERTs. Add a test that fails if runtime code
  (`core/`, `bot_ops/`, `bot_transport/`, `notifier_ops/`, `api_routes/`,
  `bot.py`, `api.py`) reads or writes any of the three columns in SQL.
  The API field named `best_streak` is a response field, not the column,
  and stays.
- **D4. The receipt says when a write lowers the Level.** The bot's
  `level_before`/`level_after` check today only announces a rise. Add the
  fall, on the same receipt, plainly: `Level {after} (was {before}).` No
  emoji, no colour on the web, no push (LVTM-0015: caused by a write, it
  rides the receipt). A rise after a fall announces "Level up!" again;
  that is true and stays. If the web has an equivalent level-up surface,
  mirror it; if not, add none.
- **D5. The formal property is turned around.** Rewrite
  `tests/formal/test_backfill_never_lowers_a_peak.py` (rename the file and
  the skill `formal-verify-backfill-peaks` to match) to check, over
  Hypothesis-generated sequences of real core writes (create/void/correct
  Entries, Completions, Backfills, Corrections, today and late): after every
  write, each Allowance's and Habit's shown Best equals its pure fold
  recomputed from scratch, and the Level equals the curve of the pure
  positive-earn fold. Remove the strict xfail. Keep the reproduction from
  this ticket (3 Snacks a day for five days, then 8 late for day five) as a
  plain example test asserting the **new** numbers: Best 4 and the lower
  XP.
- **D6. The docs follow the decision.** Update every place that states the
  old rule: `CONTEXT.md` (glossary: high-water mark, Best, Backfill,
  Correction, Level), `docs/adr/README.md` (add 0040's row; mark 0027
  superseded and 0025/0012 amended), a one-line amendment banner at the top
  of 0012, 0025 and 0027 pointing at 0040, and the module docstrings that
  cite LVTM-0027 or "held, never lowered" (`habit_log.py`,
  `allowance_log.py`, `habits.py`, `economy/level.py`, `economy/fold.py`,
  `economy/price.py`, `repair_hooks.py`, `goals.py`). A comment that
  reasons from the deleted behaviour is a tripwire (CLAUDE.md); leave none.
  `.claude/skills/formal-verify-backfill-peaks` and any skill text naming
  the old property change with D5.

## Out of scope

- Any change to how a loss is priced, to windowed XP, to the heatmap, or to
  Shields.
- Dropping the dead columns (a later migration, if ever).
- Any UI that distinguishes Correction from Backfill: unchanged.

## Acceptance

Each item proved by a test that fails with the change reverted; name the
mutant in the report.

1. The ticket's reproduction, as a pytest example, reads Best 4 and the
   lower XP peak after the late Entry. Mutant: reinstate `max(stored, …)`
   in either `best_streak` or `level`.
2. Same-day truth: a Cap day under bound this morning, logged over bound
   this evening, drops today's Best and Level at once.
3. A Habit Best rises on a Backfill and falls on a void, both by the fold.
4. The column-ban test fails if any runtime SQL reads or writes the three
   columns. Mutant: add one read back.
5. The bot receipt for a write that lowers the Level contains
   `Level N (was M).`; one that raises it still says Level up; one that
   leaves it alone says neither.
6. The rewritten formal property passes with no xfail; mutants: reinstate
   either stored read, or skip re-folding the Level.
7. Green full `scripts/verify-all`, cited by its summary file.
   `tests/test_file_size_budget.py` passes; lower any pin a change shrinks.

## Notes for the agent

- Never open `lifeview.db` or `~/LifeView/data/lifeview.db`. Never build
  into `web/dist`. Never start `bot.py`, never send a real Telegram
  message. Never use ports 8000/5173/4173 for your own servers.
- No private names in code, tests, commits or reports; "Snacks" is the
  ticket's own invented example and is fine.
- Commit per decision; stage files by explicit path.

## Outcome (2026-11-30)

Commits 3a9f75f (D1), a0d7efb (D2), 4d9125f (D3), 3901930 (D4), ee8949d
(D5), ac0fd7a (D6). The formal check is now
`tests/formal/test_a_shown_peak_is_the_fold.py` (skill
`formal-verify-shown-peaks-are-folds`), no xfail. Beyond the text:
`GET /widgets/progression-badge` no longer returns `xp_high_water`.
An Allowance Best still counts closed periods only, as its current streak
does, so a Cap day broken this evening moves the Level and a Habit Best at
once and an Allowance Best only once the day closes. The orchestrator's
mutant (a loss nets against the Level) was caught by two tests. The first
orchestrator run failed one coverage screenshot: a 158 flake (the taller
panel reached the animating tab bar), fixed in d67e9c3, 40/40 repeats.
