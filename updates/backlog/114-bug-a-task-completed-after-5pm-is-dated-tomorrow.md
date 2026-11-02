# 114 — Bug: a task completed after 5pm is dated tomorrow

Status: **needs-verification then ready-for-agent** — found 2026-09-29
Found by: the 107b fix pass, while fixing the identical bug in new code
Severity: **HIGH if confirmed** — it mis-dates history, and history is folded

## The defect

`core/items.py:319` dates a Task completion with SQLite's `strftime`:

```sql
UPDATE item SET status = ?, completed_on = strftime('%Y-%m-%d', 'now') ...
```

**SQLite's `'now'` is UTC.** Every period boundary in this system is
`America/Los_Angeles`, fixed and recorded
([LVTM-0008](../../docs/adr/0008-period-alignment-follows-reconciliation.md);
`core/periods.py` uses `ZoneInfo("America/Los_Angeles")` throughout). Pacific
is UTC−7 in summer and UTC−8 in winter, so **between 17:00 and midnight
Pacific the two disagree by a day.**

Reproduced live on 2026-09-29 at ~20:15 Pacific:

```
sqlite  date('now')   -> 2026-09-30
python  date.today()  -> 2026-09-29
```

So a Task completed at 6pm Pacific records `completed_on` as **tomorrow**.

`core/items.py:177` has the same call for `created_at`'s date component, and
`core/task_due_dates.py:158` uses `MIN(?, strftime('%Y-%m-%d','now'))` — the
`MIN` clamps it against `due_date`, which mitigates but does not remove it.

## Why it matters more than a cosmetic off-by-one

`Item.completed_on` is read by the closed-period fold. Per
[LVTM-0022](../../docs/adr/0022-the-heatmap-is-the-economy-drawn.md) the
heatmap is `satisfied ÷ required`, and a Task completed on time but recorded
a day late can:

- land in the **wrong heatmap cell** — yesterday reads incomplete, today reads
  complete;
- put a completion **after its own due date**, so
  `core/economy/goal_task_units.py` prices it Forgone rather than earned;
- record a completion on a **day that had not happened yet** at the moment of
  writing, which no other event source in this system does.

⚠️ It is also the mirror image of a guard that already exists:
`core.habit_log.record_completion` **refuses** `completed_on > today`. Habits
are safe precisely because they take `completed_on` as an injected `date`
argument. Tasks are not, because they compute it in SQL.

## What is NOT affected

- **Habits and streaks** — `record_completion(habit_id, completed_on: date)`
  takes the date from the caller, and callers get it from the injected `today`.
- **Entries, Goal readings, day freezes** — same injected-`today` pattern.
- `deleted_at` / `created_at` **timestamps** — these are instants, and a UTC
  instant is correct. Only the places a UTC *date* is used as a domain day
  are wrong.

## ✅ Blast radius, measured 2026-10-03 — step 1 is DONE

The ticket's step 1 said to establish the blast radius before touching
anything. It has been measured, read-only, against the live database.

**The exposure is small and bounded: 14 completed Items in total, all with a
`completed_on`.** Every one of them landed on a day carrying substantial other
activity (28–37 Entries and 10–12 Habit completions each), so **none shows the
isolated-dead-day signature** a UTC-rollover artifact would leave.

⚠️ **But the risk window is provably reachable for this user.** Completion
*times* are not stored, so the direct test is impossible — however `created_at`
is a UTC instant and can be converted:

```
item 11   created 2026-09-13T03:07:15Z  =  20:07 Pacific on 2026-09-12
          completed_on = 2026-09-12          <- the CORRECT Pacific date

item  8   created 2026-09-12T22:26:21Z  =  15:26 Pacific on 2026-09-12
          completed_on = 2026-09-13          <- a later day, unremarkable
```

Item 11 was created at **8pm Pacific**, squarely inside the 17:00–24:00 window
where UTC has already rolled over, which proves the user is active in that
window. Its `completed_on` nevertheless reads the correct Pacific day — so on
the evidence available **no live completion demonstrably exhibits the bug**,
while the condition that triggers it demonstrably occurs.

**What this means for the fix:**

1. ⚠️ **Do not write a data repair.** There is no identified wrong row, and a
   speculative repair would be a Correction that re-folds the economy and may
   lower `xp_high_water` — changing real history to fix a defect nothing shows.
   Fix the write path; leave the 14 existing rows alone.
2. The fix is therefore **forward-only and cheap**: inject `today`, add the
   `completed_on > today` refusal `core.habit_log.record_completion` already
   has, and grep every remaining `strftime('%Y-%m-%d', 'now')` for a UTC
   *domain day* (a UTC *instant* is fine).
3. ⚠️ **Re-measure before shipping.** This radius is 14 items as of
   2026-10-03. The window is reachable, so the count of genuinely-wrong rows
   can only grow while the bug is live.

The identical bug was found and fixed in new code during the training build —
`core.training.programs.create_program` established `program_active_version` with SQL
`strftime('now')` and a Program created after 17:00 Pacific established on
*tomorrow*, so `resolve_active_as_of(its own creation date)` raised. See
`tests/test_program_active.py`'s establishment class for the shape of the
regression test, including why it anchors years in the past: asserting against
"today" makes the test pass for the 17 hours a day the two zones agree, and a
test that cannot fail most of the time is not coverage.

## ⚠️ Verify before fixing, because a fix moves history

Do not change the write and walk away. The existing rows were written under
the buggy rule, so:

1. **Establish the blast radius first.** Completion *times* are not stored, so
   the damage cannot be read off the table directly. Cross-reference
   `item.completed_on` against `notifications_sent`, `unclassified` and any
   `capture` timestamps that share a day, and against
   [58](../shipped/58-event-rows-record-their-surface.md)'s `source` column —
   a `bot`-sourced completion has a Telegram update behind it.
2. **Decide explicitly whether to repair the existing rows.** Correcting a
   `completed_on` is a **Correction** under
   [LVTM-0025](../../docs/adr/0025-a-correction-differs-a-backfill-completes.md),
   so it re-folds the economy and may lower `xp_high_water`. That is the
   correct mechanism and it must route through `core/repair_hooks.py` — but it
   is a deliberate act, not a migration side effect.
3. **Never let the repair lower a streak** a user honestly earned. This is 09
   D8's honest-logging tax arriving on yet another gauge.

## The fix, once the radius is known

Inject the date, exactly as `record_completion` does and as
`core.training.programs.create_program` now does after the same bug was found there:

- `set_status` / `complete_item` take `today: date` as a required argument.
- `today_pacific()` is called **only at entrypoints** — `bot.py:290` names
  itself "the one legitimate wall-clock call site" — and the API already
  injects `today` via `api_routes/deps.py`.
- Add the same `completed_on > today` refusal `habit_log` already has.
- ⚠️ Grep for **every** remaining `strftime('%Y-%m-%d', 'now')` and judge each:
  a UTC *instant* is fine, a UTC *domain day* is not.

## Tests

1. **A completion dated with an injected `today` ignores the wall clock.** Use
   a date years in the past so the test fails at **any** hour — asserting
   against "today" makes the test pass for the 17 hours a day the two zones
   agree, and a test that cannot fail most of the time is not coverage.
2. `completed_on > today` is refused, matching `habit_log`.
3. A completion at 23:00 Pacific lands on that Pacific day, across **both** a
   PDT and a PST date (the offset differs, so test both).
4. No `strftime('%Y-%m-%d', 'now')` remains anywhere a domain day is written —
   assert by grepping the source, so a new call site fails the suite.
