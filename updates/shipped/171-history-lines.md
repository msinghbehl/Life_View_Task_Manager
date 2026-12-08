# 171 — History lines: Corrections and Backfills, only on your word

Status: ready-for-agent (after 170 merges)
Batch: goal-shaping agent, slice 6 of [165](165-the-goal-shaping-agent.md).
Decisions: LVTM-0042's "History may be rewritten only on your word";
**Correction**, **Backfill**, **Change set** in `CONTEXT.md`.

## Why

A coach that never looks back is no coach, so the agent may notice a suspect
record — but a suspect value cannot tell a typo from a change of mind. History
lines therefore exist only on **your statement in the chat**, sit apart on the
review screen under *rewrites history*, and show what they move in closed
periods.

# Implementation spec

## Decisions

- **D1. Line kinds** in `core/change_sets/lines.py`, each calling the existing
  writer (which already runs the repair hooks — re-pricing XP and queuing
  coaching-note regeneration):

  | kind | writer |
  |---|---|
  | `habit_backfill {habit_id, completed_on}` | `core.habit_log.log_completion` |
  | `habit_void {habit_id, completed_on}` | `core.habit_log.void_completion` |
  | `entry_backfill {allowance_ids, amount, unit, occurred_on, note?}` | `core.entries.create_entry` |
  | `entry_void {entry_id}` | `core.entries.void_entry` |
  | `reading_backfill {goal_id, amount, occurred_on, note?}` | `core.goal_readings.add_reading` |
  | `habit_correct {habit_id, version_id, weekdays? / n_per_week?}` | `core.habits.correct_schedule` |
  | `allowance_correct {allowance_id, version_id, amount}` | `core.allowances.correct_bound` |

  Dates must be **before `today`** for backfills (today's capture is the
  bot's job, not a Change set's) and not before the entity's start.
- **D2. `HISTORY_KINDS`** — a frozenset of these seven. Every line of a
  history kind **must** have `reason_source = "chat"`; `log` and
  `standing_fact` are refused for them ("a history line needs your own
  words"). Enforced in `propose`, re-checked at approval.
- **D3. Impacts**, computed on the copy before/after (reusing 166's
  pattern):
  - backfill/void on a Habit: `Tue 2026-12-01 marked done: streak 4 → 9,
    Best 11 unchanged; re-folds November's coaching note.` (the last clause
    only when `core.coaching_regen_queue` would queue one on the copy — read
    the copy's queue table before/after rather than re-deriving the rule).
  - entry backfill/void: `+450 CALORIES on 2026-12-01 against "Calories":
    that day goes met → breached.` (the closed period's outcome before → after,
    via the period-outcome fold).
  - reading backfill: `Reading 182.4 on 2026-12-01: current 183.0 → 182.4.`
  - correction: `Corrects the bound from 2026-11-01 as never true: 2400 → 2100;
    3 closed periods change outcome; Best 9 → 6.` (count of closed periods
    whose outcome differs before/after).
- **D4. Payloads.** `GET /change-sets/pending` lines gain `rewrites_history:
  bool` (from `HISTORY_KINDS`). The Telegram request message adds
  `(K rewrite history)` when K > 0.
- **D5. Web.** `/changes` renders history lines in their own group after the
  others, headed **Rewrites history** with one sentence: "These change days
  already closed — streaks, Best and coaching notes move." Same row component.
- **D6. MCP.** `get_life_view_context` must expose what a history line needs:
  each Habit's and Allowance's version ids with `effective_from` and value,
  and the last 30 days of completions / entries (id, date, amount) per
  entity. `instructions.md` adds: you may point out a record that looks
  wrong, as a **question**; propose a history line only after the user says
  what really happened, quoting them, with `reason_source: "chat"`.

## Tests

- pytest: each kind dry-runs and applies with the writer's effect on live;
  a history line with `reason_source` `log`/`standing_fact` refused; a
  backfill dated today or in the future refused; impact texts literal on
  fixtures (streak/Best before→after; outcome flip; corrected periods count);
  the coaching clause appears only when a note exists for that month;
  `rewrites_history` in the payload; the Telegram text count.
- Playwright: the Rewrites history group renders with its sentence; visual
  snapshot for `/changes` updated deliberately.

**Mutation proofs:** allow `log` as a history line's source; drop the
before-today check; mark `habit_backfill` as not history; count corrected
periods as zero always.

Gate: `scripts/verify-all` green.

## Out of scope

Program and system lines (7–8); inferring Correction vs Supersede (never).

## Comments

**2026-12-07 — accepted by the orchestrator at `9228f07`.** Implementer's
`verify-all` PASS 52 rows (`.verify-runs/verify-all-2026-12-07T10-36-14Z.txt`);
`formal-verify-shown-peaks-are-folds` passed. Re-verified: full pytest
`5022 passed, 19 skipped`, ruff clean; the chat-only source mutant re-run by
hand (15 red), restored green.

Departures accepted: parsers moved to `fields.py` and history impacts to
`history_impacts.py` (300-line budget); history id fields take no `{"line": N}`
reference; the coaching-note clause appears on every history kind whose copy
queued a regeneration; a weekday-set schedule correction counts each day no
longer due as a changed outcome; `instructions.md` bullets trimmed to stay
under its 60-line pin.
