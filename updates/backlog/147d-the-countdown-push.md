# 147d — The Countdown push, 06:00–07:00

Status: backlog
Parent: [147](147-make-the-gym-commitment-loud.md) (grilling outcome, decisions 9, 10, 12)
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
