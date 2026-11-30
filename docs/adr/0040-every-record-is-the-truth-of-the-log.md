# LVTM-0040 — Every record is the truth of the log; nothing derived is stored

Decided 2026-11-30 by the user, answering
[125](../../updates/backlog/125-design-a-late-entry-lowers-a-shown-peak.md)'s
open question. **Supersedes [LVTM-0027](./0027-high-water-marks-are-stored-folds-are-not.md)**,
**amends [LVTM-0025](./0025-a-correction-differs-a-backfill-completes.md)**
(the two acts no longer differ in what they do to a record) and
**amends [LVTM-0012](./0012-xp-is-windowed-growth-from-a-baseline.md)**
(the Level may fall, but never from a loss).

## Decision

A **Best** (Habit or Allowance) and the **Level** are folds of the current
log, read fresh every time, like every other number in the system
(LVTM-0006, now without exceptions):

```
best(entity)  = the longest run of met periods in the log as it stands now
level         = curve(Σ realized earns, all time, in the log as it stands now)
```

Whatever changes the log moves them, whichever way the truth goes: logging
today, a late Entry for a closed day, a Correction, a void. An open period
counts as the log says it stands right now, so logging over a Cap this
evening takes back what this morning showed.

The user's words: *"I would prefer to show actual reality here … it should
adjust today and reflect the actual truth"*, and then, for closed days,
*"Truth everywhere"*.

## What still holds

- **The Level never falls from a loss.** It still folds positive earns only;
  a missed gym day, a Breach or a lost streak adds nothing negative to it
  (LVTM-0012, LVTM-0014). It falls only when the log changes to say an earn
  never happened.
- **Correction and Backfill stay two named acts** in the UI and the write
  paths (they mean different things to the person logging), but they no
  longer move a record differently.
- XP stays windowed and carries its `since` date; no lifetime total is
  rendered.

## Consequences

- `habit.best_streak`, `allowance.best_streak` and
  `economy_state.xp_high_water` are no longer read or written. The columns
  stay (migrations are append-only once live); nothing derived is stored.
- ⚠️ **Honest late logging can now cost you a record.** LVTM-0025 refused
  that because it taxes honesty (09 D8's argument). The user accepted it:
  a record that counts a day you did not meet is not one they want. Logging
  smaller to protect a record remains the failure mode to watch; the answer
  to it is that the record is only ever the log, so there is nothing to
  protect except the log being true.
- 125's finding (a late Entry lowers a Best and an XP peak you were already
  shown) stops being a bug: it is the rule.
- The formal property (once `tests/formal/test_backfill_never_lowers_a_peak.py`,
  now `tests/formal/test_a_shown_peak_is_the_fold.py`) is replaced by its opposite: a shown Best and Level always equal the fold.

## Considered options

- **Keep LVTM-0025/0027, persist what is shown before every write** (125's
  scratch-proven fix). Rejected: a day broken this evening would stay in this
  morning's Best.
- **Truth for the open period only; closed days keep the high-water mark.**
  Offered as the recommendation, rejected: the user wants the same answer on
  every day.
