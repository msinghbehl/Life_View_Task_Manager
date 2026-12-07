---
name: formal-verify-progression
description: Property-checks the gym progression fold (tickets 129, 139, 140, 144), the code that decides the weight the next Session opens at, and the Gain that a Stall reads (ticket 147a), over Hypothesis-generated training logs replayed through the real core.training writes. Use when a change touches progression.py, gain.py, progression_e1rm.py's epley_strength, progression_reads.py, progression_rule.py, calibration.py, bodyweight.py, prescription.py, log_set/backfill_set/void_set/correct_set, finish_session/open_session, or Completeness, or the cardio folds (cardio_progression.py, cardio_completeness.py, cardio_gain.py).
---

# Formal check: the progression fold's promises

The fold reads a Slot's latest finished Session and sets the load, reps and sets the next Session opens at (ticket 129). A wrong number there gets lifted with a real weight. Ticket 139's bug opened a 140 lb leg curl at 40 lb, and no unit test had thought of that case.

**Tool: Hypothesis on the real code.** No verifier runs on this Python and SQLite code, so this is not a proof. Hypothesis generates whole training logs. It replays each one through `open_session`, `log_set` (with `rir`), `backfill_set`, `correct_set`, `void_set` and `finish_session` against a fresh migrated in-memory DB, then shrinks any failure to the shortest log. A pass covers the logs it explored within the bounds below, not every possible history.

## The properties

| | Property (one sentence) | Harm if broken |
| --- | --- | --- |
| P1 | If the next load is a number nobody lifted or prescribed in the judged Session, it is one or two of the Slot's increments above the load every live set reached: the lightest set above 0, or 0 when every set was at bodyweight (ticket 146). | The next Session opens at a jump from a weight nobody lifted: 139's 5 lb bench from a "pick your weight" 0, or 143's 145 lb leg curl after 10, 10 at 120 lb. |
| P2 | Inside an exercise's 14-day window, the next load is one the judged Session lifted (its prescribed load if nothing live was logged), and the rep range is unchanged. A bodyweight Session opens next at bodyweight. | Calibration jumps instead of settling (139 D2). |
| P3 | Logging sets and then `correct_set`-ing them, before the next Session opens, gives the same `progress_for_slot`, `stall`, `next_prescription`, `session_progression` and Completeness as a fresh DB where each set was logged right. | A fixed typo keeps steering the weight, or the Completeness XP (140). |
| P4 | Logging a Session's sets in any order gives the same verdict, next prescription, stall and Completeness. | Effort is read off the last set, not the hardest one (140). |
| P5 | Finishing a Session and then adding its later sets with `backfill_set` gives the same `progress_for_slot`, `stall`, `next_prescription`, `session_progression` and Completeness as logging every set before Finish (ticket 149). | A Backfill that the fold reads differently from an honest log: a lost `rir`, a skipped set number, or a set that does not count. |
| P6 | Every set `session_gains` names is at least as heavy as the bar modelled from the log, and there is no Gain without a bar (ticket 147a, LVTM-0039). | A lighter set counts as a Gain, so a Stall and a missed 2-week window are hidden by an easy day. |
| P7 | Against a bar lifted with load, a Gain is never a set of 1 or 2 reps. | A heavy single counts as progress where the estimate is no longer trustworthy (LVTM-0039's 3-rep floor). |
| P8 | A Session with no Gain still has none after one more set weaker than its bar: one rep fewer at the bar's load, or 10 lb lighter. | A set that beats a weaker bar than the real one (the last Session, say) counts, so a dip and a recovery manufacture a Gain. |

"Judged Session" means the Slot's most recent finished Session, the one `next_prescription` reads. P1/P2 are checked after every finished Session of the log. P3, P4 and P5 replay the log into two DBs in lockstep and compare every fold after every Session. P6, P7 and P8 are checked after every Session, finished or open, against a bar the test computes from the log itself (`_modelled_bar`: the strongest live set in the 21 days before, Epley for a loaded set, reps for a load-0 one, any loaded set above any load-0 one, ties to the heavier). P8's added set is a real `log_set` (open) or `backfill_set` (finished) and stays in the log for later Sessions.

## Run it

```bash
.venv/bin/python -m pytest tests/formal/test_progression_properties.py -q        # ~25s
```

It also runs inside `scripts/check.sh`'s pytest step. Needs `hypothesis==6.140.2` (the `dev` extra in `pyproject.toml`).

**Read the result:**
- `8 passed` is the expected state for this file. (`tests/formal` as a whole also runs `formal-verify-shown-peaks-are-folds`' check, which has no open finding.)
- A P1/P2 failure prints the claim, `next_prescription -> {...}`, and the shrunk log as steps in the code's words, for example `[2026-01-06] open_session -> 1 x 8-10 @ 0 lb; log_set #1 10 reps @ 10 lb; finish_session`.
- A P3/P4/P5 failure names the first fold that differs (`progress_for_slot differs:`), prints both values, and prints both logs.

**Real bug or modelling error?** Replay the printed steps by hand with the same `core.training` calls on `connect(":memory:")` + `run_migrations()`. Then read `next_prescription(conn, get_slot_or_raise(conn, slot_id))`. If the hand replay gives the same number, the bug is real. If it does not, the model has drifted. Look first at the three places where the test states a rule itself: `_inside_window` (139 D1's window, computed from the log), `History.step()` (the increment: the Slot's override, else 50 for barbell) and `_modelled_bar` (147a D2/D3's bar, with its own literal 21 days).

## What it models

`tests/formal/progression_log.py` holds the generator and the replay. `tests/formal/test_progression_properties.py` holds the properties.

- **One Program, one Card, one Slot** of `target_sets` ∈ 1..3 × 8–10 reps. The Program is linked to a 3-per-week Habit, so Completeness is real. Equipment is `barbell`, `machine` or `body only`. The increment override is none, 25 or 100. The seed load is 0, 400 or 1000.
- **1–8 Sessions**, 1–9 days apart, starting 2026-01-05, so the 14-day window is crossed. Each Session has 1–4 sets. 3 in 4 Sessions are finished.
- **Set values are symbolic** and are resolved against the Session's own frozen `prescribed_set` at replay. Reps are `rep_lo − 2`, `rep_lo`, `rep_hi` (weighted ×3), `rep_hi + 2`, or 2 (ticket 147a, so P7's floor is reachable). Loads are 0, the prescribed load (weighted ×2), ±10 lb from it, or 140 lb. `rir` is none, 0, 1, 2 or 3 (ticket 151: Failed, 0-1, 1-2, 3+ left, hardest first).
- **Backfill (P5)**: the P5 replay finishes the Session first, then adds the later half of its log-order sets with `backfill_set` (a one-set Session backfills its only set). Voids and corrections of those sets land after, as in a straight log.
- **Fixes**: each set gets 0–2 corrections (`correct_set`, skipped when it would change nothing) and a 1 in 4 void (`void_set`). Fixes land before or after `finish_session`, always before the next Session opens.
- **Bounds**: 150 examples for P1/P2 and P6–P8, 100 for P3/P4/P5, `derandomize=True` and no example database, so every run explores the same logs.
- **Pinned examples** (`@example`, built in `progression_log.py`): `BODYWEIGHT_BELT` (a weighted dip past the window, which may jump from bodyweight), `ZERO_PAST_WINDOW` (139 D3), `LIVE_LEG_CURL` (the user's first Session), and `LIGHTER_PAST_WINDOW` (143's finding, fixed by 146: a Session lifted lighter than planned, pinned on P1). Generation rarely reaches the first two, so they are pinned to keep P1's bodyweight clause from being vacuous.

## Coverage record

- **Covers:** `core/training/gain.py` (`session_gains`, `bar_before`, `is_gain`, `_strength`, `_lifts`), `core/training/progression_e1rm.py` (`epley_strength`), `core/training/progression.py` (`_progress_for_prescribed_set`, `progress_for_slot`, `stall`, `session_progression`, `_recent_finished_prescribed_sets_for_slot`, `_live_slot_increment_for`), `core/training/progression_reads.py` (`logged_reps_and_rir`, `live_loaded_sets`), `core/training/progression_rule.py` (`progress_from_log`, `resolve_increment_kind`, `equipment_increment_kind`), `core/training/calibration.py` (`calibration_start`, `calibration_window`, `calibrated_verdict`), `core/training/bodyweight.py` (`is_bodyweight`, `_latest_loads`, `slot_is_bodyweight`), `core/training/prescription.py` (`next_prescription`), `core/training/sessions.py` (`open_session`, `finish_session`), `core/training/session_log.py` (`log_set`, `append_set`, `void_set`, `session_detail`), `core/training/session_backfill.py` (`backfill_set`), `core/training/session_correction.py` (`correct_set`), `core/training/completeness.py` (`habit_day_completeness`).
- **Sync commit: `ab1457b`** (ticket 147a). To see whether the check needs another look, run `git diff ab1457b -- <covered files>`. Move the sync commit forward only after you confirm that this page and the test still describe the code at the new commit.
- **Proven able to fail (2026-11-10)**, each mutant applied by exact edit, then restored:
  - P1 caught `if window_end is not None or never_lifted:` → `if False:` (139's original bug). It shrank to a log lifting 10 reps at 10 lb on a 0 prescription that opens next at 5 lb. P2 also fails on this mutant.
  - P1 alone caught dropping `or never_lifted` (139 D3), with a 0-prescribed Session past the window lifted at 10 lb that opens next at 5 lb.
  - P2 alone caught `→ if never_lifted:` (the window ignored). It shrank to one bodyweight Session (10 reps at 0 lb) whose next rep range became 8–11.
  - P3 alone caught dropping `AND voided_at IS NULL` from `logged_reps_and_rir`, where a corrected set counted twice (`basis.reps [6, 6]` against `[6]`). Dropping it from `live_loaded_sets` failed P1, P2 and P3.
  - P4 alone caught `min(efforts)` → `efforts[-1]`, where the stated effort followed the last set logged.
  - P5 alone caught `backfill_set` passing `rir=None` to `append_set` (the progression verdict's effort differed) and passing `max(reps - 1, 0)` (2026-11-12). Neither the other four properties nor the shape of a straight log can see a Backfill, so P5 is the only property on this path.
  - 2026-11-14 (ticket 147a), each by exact edit to `core/training/gain.py`, then written back: P7 alone among the properties caught dropping the 3-rep floor (`lift.reps >= 0`). P6 caught allowing a lighter set (`lift.load >= 0`), taking the bar from the previous Session instead of the 21-day best, counting voided sets (P3 also fails), and excluding open Sessions from the bar, which is the only mutant P8 also caught. None of P6–P8 can see a Session being its own bar (it removes Gains, never adds one), a changed window length, the tie order, the stricter floor, or the next-Gain numbers; `tests/test_147a_gain.py` and `tests/test_147a_stall.py` guard those by example.

## Cardio (ticket 177)

`tests/formal/test_cardio_properties.py` replays generated Bout logs through `create_cardio_slot`, `open_session`, `log_set`, `log_bout`, `void_bout`, `finish_session` and `void_session`. One Card with one cardio Slot (min_lo 10, 20 or 25; span 0, 5 or 10; Zone 2-4; increment none, 0 or 3), half the time with a 3-set strength Slot. 1-6 Sessions, 1-5 days apart, each with 0-3 Bouts whose length is set from the Session's own frozen range (half the bottom, the bottom, one second short of the top, the top, past it) at the prescribed Zone or one either side. A Bout is voided 1 in 4, a Session is left open 1 in 4 and voided 1 in 8. "Qualifying" is computed by the test from the log.

| | Property | Harm if broken |
| --- | --- | --- |
| C1/C2 | The range a Session freezes is the one the fold said; the next range never falls, keeps its Zone, and moves only after a finished, live Session with a qualifying Bout. | A range that drops, or grows on a ride above the Zone. |
| C3 | An increment of 0 never moves. | An interval Slot that keeps growing. |
| C4 | A qualifying Bout moves the range by the increment, 5 when unset. | A NULL increment read as 0, so nothing ever progresses. |
| C5 | Completeness is an exact Fraction in [0, 1]. | A gym day priced above full. |
| C6 | On `progression_log`'s strength-only logs, Completeness equals `min(1, logged_sets / prescribed_sets)`. | 177's cardio terms leaking into a strength day. |
| G1 | Every live Bout `cardio_gain.is_gain_bout` calls a Gain has a bar (`bar_before`) and beats it: at or below its Zone, at least as long, and longer or farther (ticket 178). Bouts at or above the prescribed Zone carry a distance. | A Gain with nothing to beat, or one that did not beat it. |

```bash
.venv/bin/python -m pytest tests/formal/test_cardio_properties.py -q        # ~12s
```

Proven able to fail (2026-12-07), each by exact edit then restored: C1/C2 caught the top test ignoring the Zone and the freeze writing the Slot's own values; C4 caught a NULL increment read as 0; C6 caught the strength formula's denominator off by one; G1 (ticket 178) caught `is_cardio_gain` answering True with no bar. Not covered: a standalone Bout (never read by these folds; guarded by example in `tests/test_177_cardio_completeness.py`), `correct_bout`, `backfill_bout`, hand edits that re-seed, and more than one cardio Slot or Card.

## Not covered

- Correcting a Session after a later one opened. The freeze (LVTM-0032) keeps the later Session's prescription, so P3 states its claim "before the next Session opens".
- `void_session`, `correct_prescription`, `edit_slot` re-seeding (`seeded_after_session_id`; ticket 153's Card editor writes through `PATCH /slots` at the default floor, so an edit made while a Session is open beats its result, guarded by example in `tests/test_153_edit_cards_api.py`), `swap_exercise` (tickets 150, 152; its seed floor and both scopes' effect on the next prescription are guarded by example in `tests/test_150_swap_exercise.py` and `tests/test_152_swap_logged.py`), several Slots or Cards (the window shared across Cards), Sessions opened out of date order, the legacy `session_rir` row (its 1 is read as 2 since ticket 151; guarded by example in `tests/test_151_four_efforts.py`), `dumbbell` and the other equipment classes, `deload_candidate`, e1RM, and the API, bot and UI above `core`.
- Timed holds (ticket 155). The generator's exercise has no `force`, so none is `static` and none refuses an `rir`. A hold's seconds ride `reps` through the same fold unchanged (155 D2), and the refusal on `log_set`/`backfill_set`/`correct_set` is guarded by example in `tests/test_155_timed_holds.py`.
- `stall` and Completeness are only compared between DBs (P3, P4). No property states what they should be.
- The Gain's other reads (ticket 147a): `last_gain_on`, `window_start`, `gain_due_on`, `next_gain`, `bar_as_of` and `program_gains`, timed holds (the generator has no `static` exercise), a bar read across Cards and Programs, and `void_session`. Each is guarded by example in `tests/test_147a_gain.py`, `tests/test_147a_stall.py` and `tests/test_147a_gains_route.py`.
- **The window's length and which lifted load D2 picks.** A window one day longer (`occurred_on <= end` in `calibration_window`) passed all four properties on 2026-11-10, because settling a day longer breaks none of them. P2 checks only that the settled load was lifted, not that it was the heaviest one in range. `tests/test_139_calibration.py` guards both by example.

## Resolved finding: a jump from a load nobody lifted (found 2026-11-10, fixed by ticket 146)

143 found that past the window a jump was added to the frozen prescribed load whatever the sets were lifted at: planned 140 lb, lifted 10, 10 at 120 lb, next Session at **145 lb**. The user chose (2026-11-10) to build on the load every set reached, so that case now opens at 125 lb. P1 was restated to that rule and the strict-xfail P1b removed; `LIGHTER_PAST_WINDOW` stays pinned on P1 so the exact case replays every run.

⚠️ Two of 146's mutants are caught by `tests/test_146_jump_from_the_load_lifted.py`, **not** by P1: building on the *heaviest* set, and letting a stray 0 set become the base. The generated logs rarely put two different positive loads in one Session that also earns a jump. Widening `progression_log.py`'s load mix would close that.

Keep this page current with `/maintain-formal-verification-skill`.
