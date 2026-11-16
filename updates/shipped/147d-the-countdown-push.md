# 147d — The Countdown push, 06:00–07:00

Status: shipped
Parent: [147](../backlog/147-make-the-gym-commitment-loud.md) (grilling outcome, decisions 9, 10, 12)
Decision: [LVTM-0037](../../docs/adr/0037-the-countdown-is-a-fourth-push.md)
(the fourth push kind, amending LVTM-0015)
Glossary: **Countdown**, **Push**, **Window** in `CONTEXT.md`
Builds on: 147c (`core/countdown.py`: `countdown_goal`, `countdown_state`,
`countdown_level`; `core/countdown_lines.py`). This ticket adds **no new
fold**: the push says exactly what Today's block says.

## Why

The user wants a morning message, alone and unmissable, every day: days left
big, the escalation colour, weight, the gym week, Gains due and eating. They
chose a fourth push kind over a Check-in line and over the Check-in's first
bubble (LVTM-0037).

# Implementation spec

## Decisions

- **D1. The kind.** `PushKind.COUNTDOWN = "countdown"` in
  `notifier_ops/messages.py`; update the enum's docstring (it says adding a
  fourth re-opens LVTM-0015: it has, by LVTM-0037; a fifth needs the same
  argument). `notifications_sent` kind `countdown`, `entity_id` = the
  Goal's id, `period_start` = today's date. Add the row to `sent.py`'s kind
  table. If `notifications_sent.kind` has a CHECK constraint, it needs a
  migration (next number, append-only); check first.
- **D2. The window.** `COUNTDOWN_START = (6, 0)`, `COUNTDOWN_END = (7, 0)` in
  `notifier_ops/schedule.py`; `due_countdown(conn, now)`: inside the window
  **and** `countdown_goal(conn, today)` is not None **and** no `countdown`
  row for that Goal today. Like every window, a missed window is skipped in
  silence and nothing replays (CONTEXT.md "Window").
- **D3. The message: one bubble, it buzzes, no keyboard.** It asks nothing,
  so no buttons; it is not silent. Plain text (the `Sender` sends no parse
  mode), built by `build_countdown(conn, today) -> CountdownPush | None` from
  147c's state and level only. Shape:
  ```
  🟠 15 DAYS LEFT · at risk
  <Goal name> · November checkpoint, Nov 30

  Weight 208.9 → 204.1 lb · 1.2 lb behind the line
  Gym 2 of 3 this week · 1 left, 2 days to do it
  Gains due: Chin-Up by Nov 26 (bodyweight × 5) · Leg Press by Nov 26 (220 × 14)
  Eating yesterday: Calories ✓ 1,980 of 2,200 · Protein 🔴 short, 120 of 150 g
  ```
  - First line: the level's emoji (🟢 on pace, 🟠 at risk, 🔴 missed), days
    left in capitals, and the level word. 🔴 only for `missed`
    (LVTM-0037/0036: red means a real miss).
  - A line is omitted when its data is absent (no weight, no linked Habit,
    no Gains due, no linked Allowance). Gains due lists **every** lift 147c
    lists, never truncated.
  - A daily Habit's line reads "done today" / "not yet today", never slack.
  - Eating: yesterday's verdict per linked Allowance; 🔴 on that line only
    for a breach (or short, for a Floor); it never changes the first line
    (decision 12).
  - Figures through the project's existing amount formatters (scaled ints,
    LVTM-0007); never a float.
  - With no Checkpoint, the second line names the Goal's own target date.
- **D4. Sending.** In `run_nightly_checks`, before the Check-in, following
  the existing build → send → `record_sent` order exactly as the Check-in
  and Last Call do (don't redesign the dedupe; the open question about
  recording before Telegram confirms is a separate CLAUDE.md gap). Add
  `countdown_sent` to `NightlyResult`. Both the Countdown and the Check-in
  may send on the same morning: two buzzes are LVTM-0037's accepted cost.
- **D5. Nothing else learns about it.** The Check-in does not mention the
  Countdown and does not drop any of its own content.

## Tests

- `schedule`: 05:59 no, 06:00 yes, 06:59 yes, 07:00 yes, 07:01 no; no
  switched-on Goal → no; already sent today → no; sent yesterday → yes.
- `build_countdown`: each level's first line (emoji, capitals, word); each
  omitted line; Gains due untruncated with 5 lifts; a daily Habit's line;
  eating ✓ / 🔴 per line and never moving the first line; figures formatted
  from scaled ints; no keyboard; `silent` False.
- `run_nightly_checks` with a fake `Sender`: at 06:30 the Countdown sends
  once and is recorded; a second tick at 06:40 sends nothing; at 08:30 both
  windows: the Check-in still sends. **Spy on the module the function is
  called from** (CLAUDE.md).
- **Live-copy proof** (scratch `.backup` only): on a migrated copy, switch on
  the dated weight-loss Goal (find it by being the live Dated Measured POUNDS
  Goal), run `build_countdown` for 2026-11-16 and print the text; then run
  `run_nightly_checks` at 2026-11-16 06:15 with a fake Sender and show it
  sent once and recorded. Print ids, never names, in tracked files and your
  report (the printed message text may go to the scratch output only).
- **Mutation proofs:** window end at 07:01; drop the dedupe; 🔴 for at risk;
  let a breach change the first line; truncate Gains due to 3; make the
  bubble silent.
- `scripts/verify-all` green, its summary file cited.

## Out of scope

- A Telegram button to act from the push.
- Any change to the Check-in, Last Call or Reminder.

---

# Shipped — 2026-11-15

## What changed

- **The kind** (D1): `PushKind.COUNTDOWN = "countdown"` and a `CountdownPush`
  dataclass (`kind`, `text`, `goal_id`, `keyboard=None`,
  `disable_notification=False`) in `notifier_ops/messages.py`; the module and
  enum docstrings now say four, by LVTM-0037. `notifications_sent.kind` is a
  free TEXT column with no CHECK (migration 0014 says so), so **no migration**.
  `sent.py`'s kind table has the row.
- **The window** (D2): `COUNTDOWN_START = (6, 0)`, `COUNTDOWN_END = (7, 0)` and
  `due_countdown(conn, now)` in `schedule.py`: inside the window, a Goal from
  `countdown_goal(conn, today)`, no `countdown` row for that Goal today. The
  edges are minute-inclusive like the others: 06:00 and 07:00 send, 07:01 does
  not.
- **The message** (D3): new `notifier_ops/countdown_push.py`,
  `build_countdown(conn, today) -> CountdownPush | None`, 147c's
  `countdown_state` and `countdown_level` worded. One plain bubble, it buzzes,
  no keyboard. First line is the level's emoji, days in capitals ("1 DAY
  LEFT", "DUE TODAY") and the level word; second is the Goal and its
  Checkpoint (or "target Dec 7"). Weight, one line per linked Habit, Gains due
  (every lift, the first two next-Gain pairs each, "missed" / "due today" /
  "by Nov 26") and Eating follow, each omitted when its data is absent. A
  daily Habit reads "done today" / "not yet today". Eating is yesterday's
  verdict per Allowance (`✓`, `🔴 over`, `🔴 short`, or "rest day"), and an
  Allowance whose period has not closed is left off; it never touches the
  first line.
- **Sending** (D4): `run_nightly_checks` runs the Countdown before the Check-in,
  in the same build, send, `record_sent` order; `NightlyResult.countdown_sent`.
  Recorded as `("countdown", goal_id, today)`.
- **D5**: the Check-in, Last Call and Reminder are untouched.
- `tests/test_notifier_push_kinds.py` now asserts exactly four members and one
  construction site for `CountdownPush`. `pyproject.toml` gives the new test file
  the same `DTZ001` per-file ignore the other notifier tests have (it builds
  naive `datetime`s on purpose).

## Choices the spec left open

- **The state does not carry names or yesterday's total.** `countdown_state`
  names Habits and Allowances by id alone, and its eating line has the verdict
  and today's gauge but not what yesterday summed to. The push reads the names
  from `habit_live`/`allowance_live`, and yesterday's total as `bound -
  remaining - buffer` as of yesterday through the public Allowance folds. 147c's
  state, route and tests are unchanged.
- **Figures.** `Unit.format` (the formatter the receipts use) with the whole part
  grouped by thousands and the unit said once, at the end of the pair: "1,980
  of 2,200 cal", "120 of 150 g", "$987.65 of $1,250.50". The spec's sketch
  left "cal" off the calorie line and put "g" on the protein one; one rule
  seemed better than two.
- **Weight reads current to target** (the web's `current → target`), and the
  pace is the 147c `behind_by`: "N lb behind the line", "ahead of the line", or
  "on the line".
- **A bodyweight lift** reads "bodyweight × 5", a timed hold "45 s", a weighted
  one "220 × 14" (the web says "5 reps" for the first; the spec's sketch said
  "bodyweight × 5").
- **A paused or unscheduled Habit** says "paused", or has no line at all, rather
  than slack.

## Tests

- pytest: `tests/test_147d_countdown_push.py`, **40 new**, plus the audit test
  in `test_notifier_push_kinds.py` rewritten for four kinds. The new file was
  seen failing first (collection ImportError: no `countdown_push`, no
  `COUNTDOWN_*`); the implementation was then written and the tests adjusted
  against it, so this is not a strict test-by-test red run. Every test's teeth
  are the mutation table below.
- `.venv/bin/pytest -q`: **4665 passed, 1 xfailed** (the xfail is
  `formal-verify-backfill-peaks`' open finding). `ruff check .`: all checks
  passed.
- `scripts/privacy_scan.py --upstream main` (run after staging): nothing found.
- `scripts/verify-all`: **PASS, 44 steps**,
  `.verify-runs/verify-all-2026-11-16T01-39-15Z.txt`. Its `check.sh --e2e` ran
  4665 pytest and 1331 Playwright tests, all passed; no Vite crash.

## Live-copy proof (scratch `.backup`, 2026-11-16)

`.backup` of the live database to a scratch file, migrated the copy, found the
Goal by data alone (the one live Dated Measured POUNDS Goal, id 3), switched it
on through `edit_goal`, then `build_countdown` for 2026-11-16 and
`run_nightly_checks` at 06:15 with a fake Sender. The script refuses a path
containing `LifeView/data` or `LifeView-backups`, one ending in `lifeview.db`,
and a missing file.

```
goal id: 3 | kind: countdown | keyboard: None | buzzes: True
tick 06:15  countdown_sent: True, 1 bubble, text identical to build_countdown's, silent False
recorded: [('countdown', 3, '2026-11-16')]
tick 06:40  countdown_sent: False, still 1 bubble
```

The message, names replaced:

```
🟠 21 DAYS LEFT · at risk
<Goal name> · target Dec 7

Weight 208.9 → 200.0 lb · 5.5 lb behind the line
<Habit name> not yet today
```

It is at risk on the weight rule alone. The Goal serves only the daily weigh-in
Habit (no gym Habit, so no Gains due) and no Allowance, so no Eating line. The
gym and the food Allowances are linked to the other Goal; the eating and Gains
lines are exercised by the fixtures instead.

## Mutation proofs

Each mutant was applied by exact string edit, the 147d test file plus
`test_notifier_push_kinds.py`, `test_notifier_schedule.py` and
`test_notifier_nightly.py` run, the original bytes written back and the
checksum compared (never through git).

| Mutant | Side | Red tests |
|---|---|---|
| M1 window end at 07:01 | spec | `test_the_window_edges[7-1-False]`, `test_the_window_is_six_to_seven`, `test_a_missed_window_is_silent_and_replays_nothing` |
| M2 drop the dedupe | spec | `test_a_second_tick_at_twenty_to_seven_sends_nothing`, `test_already_sent_today_is_not_due_but_yesterday_does_not_count` |
| M3 red for at risk | spec | `test_the_first_line_is_the_levels_emoji_the_days_in_capitals_and_the_word[at_risk]`, `test_a_checkpoint_names_its_month_and_date`, `test_the_weight_line_is_current_to_target_and_how_far_off_the_line` |
| M4 a breach changes the first line | spec | `test_a_breach_is_red_on_its_line_and_never_moves_the_first_line` |
| M5 Gains due truncated to 3 | spec | `test_gains_due_lists_every_lift_never_truncated` |
| M6 the bubble is silent | spec | `test_the_push_is_one_plain_buzzing_bubble_with_no_keyboard`, `test_it_sends_once_at_half_past_six_and_records_the_goal_and_day` |
| M7 record before the send | over | `test_a_send_that_fails_records_nothing` |
| M8 a countdown row suppresses the Check-in | over | `test_the_checkin_still_sends_at_half_past_eight_after_the_countdown` |
| M9 a daily Habit reads slack | over | `test_a_daily_habit_reads_done_or_not_yet_never_slack[False-…]`, `[True-…]` |
| M10 yesterday's total read as of today | over | `test_eating_says_yesterdays_verdict_with_figures_per_allowance`, `test_a_breach_is_red_on_its_line_and_never_moves_the_first_line`, `test_money_reads_through_the_unit_formatter` |
| M11 a short Floor reads "over" | over | `test_eating_says_yesterdays_verdict_with_figures_per_allowance` |
| M12 a breach is not red | over | `test_a_breach_is_red_on_its_line_and_never_moves_the_first_line`, `test_eating_says_yesterdays_verdict_with_figures_per_allowance` |
| M13 behind and ahead swapped | over | `test_a_weight_below_the_line_says_ahead`, `test_the_weight_line_is_current_to_target_and_how_far_off_the_line` |
| M14 no thousands grouping | over | `test_eating_says_yesterdays_verdict_with_figures_per_allowance`, `test_money_reads_through_the_unit_formatter`, `test_a_breach_is_red_on_its_line_and_never_moves_the_first_line` |
| M15 a bodyweight lift reads as bare reps | over | `test_a_next_gain_reads_as_numbers[bodyweight-…]` |
| M16 a Checkpoint is ignored in the second line | over | `test_a_checkpoint_names_its_month_and_date` |
| M17 the send is skipped but still recorded | over | `test_it_sends_once_at_half_past_six_and_records_the_goal_and_day`, `test_a_second_tick_at_twenty_to_seven_sends_nothing`, `test_a_send_that_fails_records_nothing`, `test_the_checkin_still_sends_at_half_past_eight_after_the_countdown` |
| M18 a missed lift is not "missed" | over | `test_a_missed_lift_says_missed_and_misses_the_countdown` |
| M19 the Goal is left out of the dedupe key | over | `test_it_sends_once_at_half_past_six_and_records_the_goal_and_day`, `test_a_second_tick_at_twenty_to_seven_sends_nothing`, `test_the_checkin_still_sends_at_half_past_eight_after_the_countdown` |
| M20 a `CountdownPush` built outside its module | over | `TestExactlyFourPushKinds::test_only_one_construction_site_exists_per_push_kind` |

M20's first attempt imported the class under an alias and stayed green (the
audit looks for the name `CountdownPush`); it was redone with the real name.
