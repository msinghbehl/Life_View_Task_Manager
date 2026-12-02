# 163 — The Overdue Check-in states the verdict and can be answered

Status: accepted 2026-12-01 (caf11bc; verify-all PASS 50 at caf11bc, .verify-runs/verify-all-2026-12-02T00-24-05Z.txt)
`verdict_reading`).

## Why

The morning Check-in already asks an Overdue dated Goal "Achieved,
Extend, or Missed?" with three buttons, and **every tap writes nothing**:
`notifier_ops/answers.py::_needs_more_than_a_tap` answers all three with
"needs a date … set it in the Goal page on the web UI". That is false
twice: Achieved and Missed need no date (161 added `mark_achieved` /
`mark_missed` routes), and the web UI cannot Extend at all. The user also
asked for the verdict to be checked against their weigh-ins rather than
remembered.

## Decisions (the user's, 2026-11-30)

1. **Nothing auto-closes** (LVTM-0011 stands): the Check-in states what
   the data says and the user answers.
2. **Achieved / Missed are answered in Telegram, behind a ✅ confirm**
   naming the Goal, the figure and "can't be undone" (LVTM-0029's gate).
3. **Extend is added to the web "Close this goal…" sheet** (161), and the
   Check-in's Extend points there.
4. The weekly average (LVTM-0041) is the figure the verdict states.

## Spec

**D1. The question states the verdict** (`notifier_ops/goal_candidates.py`
`overdue_goal_candidates`). For a measured `level` Goal with a
`verdict_reading(target_date)`:

```
"<Goal>" was due Dec 7. Week of Nov 30: avg 207.4 lb vs target 200.0 lb — short by 7.4.
Achieved, Extend, or Missed?
```

"short by" / "met by" from the Goal's direction. A `sum` Goal states its
total vs target the same way; an unmeasured Goal keeps today's text. No
verdict word is preselected and no button is hidden (LVTM-0011). Dedupe
key unchanged (asked ~once per `target_date`, LVTM-0023).

**D2. Achieved / Missed taps** (`notifier_ops/answers.py`): replace
`_needs_more_than_a_tap` for `overdue_goal` with a handler that does
**not** write on the first tap. It returns a confirm bubble through the
bot's existing `confirm:`/`cancel:` pending mechanism
(`bot_transport/state.py`), text:
`Close "<Goal>" as Missed? Week of Nov 30 avg 207.4 vs target 200.0. This can't be undone.`
✅ calls `core.goals.mark_missed`/`mark_achieved` with `today`; the
receipt is `🏁 "<Goal>" closed: Missed.` (+ the Level line on Achieved via
`level_change_line`, as other writes do). ✖ writes nothing and says so.
A Goal already closed (on the web, or by an earlier tap) answers in words,
never a raise ("already closed as Missed on Nov 30 — nothing changed").
Keep `answers.py` pure (its module rule); the pending/confirm wiring stays
in `bot_transport`.

**D3. Extend tap** answers in words, truthfully: `To extend, open Life
View → Areas → <Area> → "<Goal>" → Close this goal… → Extend. It needs a
new date and a reason.` Nothing written. (`review` keeps its current
reply.)

**D4. Extend on the web.** `POST /goals/{goal_id}/extend` with body
`{target_date, reason}` (both `Any`, `extra="forbid"`, ticket 32) →
`core.goal_extensions.extend_goal` with `today`. 409 when slips are
exhausted (3) or the Goal is closed; 422 for a past date, a date not
after the current one, or an empty reason — refused in `core` if
`extend_goal` does not already refuse it (check, and add the guard there
if missing). The sheet (`CloseGoal.tsx`) gains a third choice,
**Extend**: a date input (min tomorrow) and a reason, the line "Uses 1
of 3 extensions (n left)", and the existing consequence copy. When
`slips_exhausted`, Extend is shown disabled with "No extensions left".
Add `slip_count` to `/widgets/goal-progress` if not present.

**D5. Docs** — CONTEXT.md **Overdue**'s "waits to be answered" names
where: the Check-in (Achieved/Missed) or the Goal's sheet (all three).
Rename `_needs_more_than_a_tap`'s docstring for what is left (`review`).

## Tests

- Candidate text: level (both directions), sum, unmeasured; uses
  `verdict_reading` (a fixture whose latest Reading would give a different
  answer from the week's mean).
- Answers: first tap writes nothing and returns the confirm text; ✅
  writes the right column; ✖ writes nothing; an already-closed Goal
  answers in words; a malformed/old payload answers in words. Prove the
  "first tap writes nothing" test by a mutant that writes on tap.
- Extend route: happy path increments slip count and records the reason;
  each refusal; a mutant dropping the past-date guard bites.
- Playwright (MSW): the sheet's Extend fields, the disabled state at 3.
- verify-lifeview: the Extend path on the web sheet. (No real Telegram:
  the bot is tested through `bot_transport` with its injected client.)
- Gate: a green full `scripts/verify-all`.

## Out of scope

- Any auto-close. A verdict on a date that has not passed (the Check-in
  only asks once a Goal is Overdue).
- Extending from Telegram (a date and a reason; LVTM-0009 sends that to a
  form).

## Outcome (implementing agent, 2026-12-01)

Built as specced, with the deviations below.

- **D1** `notifier_ops/goal_verdict.py` (new) reads `verdict_reading` (level)
  or `current_value` (sum); `goal_candidates._overdue_text` builds the text.
  An unmeasured Goal, or a level Goal with no completed week by its due
  date, keeps the old text. Dedupe key untouched.
- **D2** `answers._overdue_goal` returns a `CloseGoalProposal` (first tap
  writes nothing). `bot_transport/callbacks.py` parks it in `state.PENDING`
  as a `PendingConfirmation(CloseGoalOperation)`; `bot_ops/close_goal.py`
  writes through `mark_achieved`/`mark_missed` on the tick, and
  `confirm_operation` appends the Level line. Closed already -> words
  (`core/goal_closed.py`, one wording for the tap and the tick).
- **D3** the Extend tap names Areas -> <Area> -> Goal -> Close this goal.
- **D4** `api_routes/goal_extend.py`; `core.extend_goal` gained the
  past-date guard (it had none); `slip_count` added to goal-progress; the
  sheet has a third choice.
- **D5** CONTEXT.md **Overdue**; `_needs_more_than_a_tap` is `review` only.

### Deviations

1. `answer_checkin` returns `str | CloseGoalProposal`, not a
   `PendingConfirmation`: `tests/test_package_layering.py` forbids
   `notifier_ops` importing `bot_ops`, so the notifier layer returns its own
   value and `bot_transport` wraps it.
2. The ✖ text is `Nothing closed -- nothing was written.` (the decline path
   has no DB, so it cannot name the Goal).
3. The sheet's extension line reads "Uses extension N of 3 (M left after
   this)" rather than "Uses 1 of 3 (n left)", which is contradictory once a
   slip exists.
4. `core.extend_goal` refuses `new_target_date < today` (today itself is
   allowed; the sheet's input is min tomorrow). One existing test extended an
   Overdue Goal to a past date; `test_extending_the_goal_re_earns_the_question`
   now extends to a future date and reads the next Check-in after it passes.
5. 409 vs 422 is decided by matching core's three state-refusal messages.
6. No migration.

### Mutants (each reintroduced, failed on an assertion, restored)

| Mutant | Caught by |
|---|---|
| first tap writes (Missed written in `_overdue_goal`) | `TestTheAnswers::test_the_first_tap_writes_nothing_and_returns_the_confirm_text` |
| the ✖ tap confirms | `TestTheTransport::test_the_cross_writes_nothing_and_says_so` |
| extend past-date guard dropped | `test_refusals_are_422_and_write_nothing[body0]` |
| verdict read from the latest Reading | `TestTheQuestionStatesTheVerdict::test_a_descending_level_goal_is_short_by` |
| tick writes the other column | `TestTheTransport::test_the_tick_writes_missed_and_the_receipt_says_so` |
| tick ignores an already-closed Goal | `TestTheTransport::test_a_tick_after_a_web_close_answers_in_words` |
| Extend tap writes an extension | `TestTheAnswers::test_extend_answers_in_words_and_writes_nothing` |
| route's 409 mapping lost | `test_a_fourth_extension_is_409` |

### Evidence

`scripts/check.sh` green; Playwright `close-goal.spec.ts` chromium 11/11 (3 new);
journey `extend-goal` PASS on iPhone 13 light and iPhone SE dark, `close-goal`
still PASS. Full `scripts/verify-all` not run by the implementer. No screenshot
baseline changed.

## Acceptance (orchestrator)

- Own mutants: the ascending met/short comparison flipped; `extend_goal`'s
  "later than the current date" guard dropped; a closed Goal's extend and
  an open-ended Goal's extend mapped to 422 instead of 409. Each fails on an
  assertion.
- ⚠️ The route maps a core `ValueError` to 409 by matching its message
  (`_STATE_REFUSALS`); the two 409 tests pin each phrase, so rewording a
  core message fails a test rather than silently becoming a 422.
- Screenshot read: the Extend choice on iPhone SE dark (the sheet scrolls
  inside 88vh; the full-page capture clips it).
- First verify-all at 20b61e4 failed 3/50, none in 163's code: the
  streaks journey's scope check is false on the 1st/2nd of any month
  (its pause lands in the future), and 162's B5 counted chart dots before
  the chart drew. Both fixed in caf11bc (tests only); verify-all PASS 50
  at caf11bc.
