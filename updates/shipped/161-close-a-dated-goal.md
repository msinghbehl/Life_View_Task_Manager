# 161 — Close a dated Goal: Achieved or Missed

Status: accepted 2026-11-30 (8574086; verify-all PASS 46 at 8574086, .verify-runs/verify-all-2026-12-01T03-14-29Z.txt)

## Why

CONTEXT.md says an Overdue Goal "waits to be answered with Achieved,
Extend, or Missed", and LVTM-0011 says reaching a target is a prompt, never
a state change. Only Extend has a way in (the bot). `core.goals.mark_achieved`
and `core.goals.mark_missed` exist, are tested, and are wired into the
economy (`fold_goal_economy`), but **no route, no screen and no bot verb
calls either**. `PATCH /entities/goal/{id}` refuses `achieved_at` and
`missed_at` by name and points at those functions, so the refusal sends the
user somewhere they cannot go. An Overdue row on Today even reads "no road
left" with nothing to tap.

Found when the user asked to close the weight-loss Goal as Missed on
2026-11-30 and there was no way to do it.

## Decisions (orchestrator, from the existing rules; nothing new to ask)

- **Web only.** Closing is a settlement act on one entity with an
  irreversible outcome, made deliberately; it belongs with the Goal block
  (LVTM-0009, LVTM-0019). No bot verb in this ticket.
- **Dated Goals only.** An Open-ended Goal has no target to meet or miss
  and folds to empty in the economy; its exit is the Review's "abandon",
  which is out of scope.
- **Allowed any time while Active, before or after the target date.**
  `mark_achieved`/`mark_missed` already allow it; the user is closing one
  today, a week before its date. Missed is still priced at `target_date`
  (the fold's rule, unchanged), so an early Missed shows its Forgone on
  the target date's day, not today's.
- **Irreversible, so a confirm step that names the consequence.** Neither
  function has an undo and this ticket adds none.
- **Never inferred from the measure.** A measured Goal at or past target
  still asks; the buttons do not preselect or hide either option.

## Spec

**D1. Two routes**, in a new `api_routes/goal_close.py` mounted under
`/goals` like `goal_checkpoints.py`:

```
POST /goals/{goal_id}/achieved   → mark_achieved(conn, goal_id, today)
POST /goals/{goal_id}/missed     → mark_missed(conn, goal_id, today)
```

- `today` from `api_routes/deps.get_today` (Pacific). No body; send
  `extra="forbid"` semantics by refusing any body field with 422.
- 404 for an unknown or soft-deleted Goal.
- 409 with the function's own message for an already Achieved/Missed Goal
  (the `ValueError`s in `core/goals.py`). Never `{"ok": true}` on a no-op.
- 409 for an Open-ended Goal: "only a dated Goal is closed; an open-ended
  one is reviewed". Guard in **`core.goals`** (both functions), not the
  route, so any future caller gets it; add the guard to both docstrings.
- 200 `{"ok": true, "status": "achieved" | "missed"}`.
- Update `api_routes/edit_refusals.py`'s two messages to name the routes.

**D2. The Goal block** (`web/src/components/area/GoalBlock.tsx`, or a new
`CloseGoal.tsx` beside it to keep the block under 300 lines): for a Goal
with `kind === 'dated'` and `status === 'active'`, a quiet text button
**Close this goal…** under the countdown switch. It opens a sheet (reuse
the existing sheet pattern, as `PlanGoalSheet` does) with:

- the Goal's name and target date;
- two choices, **Achieved** and **Missed**, neither preselected;
- the consequence, in one line each: Achieved "earns this Goal's XP";
  Missed "counts as forgone on {target date}; no XP is taken";
- "This can't be undone." and a confirm button disabled until a choice
  is made; Cancel.

`--bad` is not used for Missed (LVTM-0036: red marks a real failure the
system detected, not a choice in a form). Writes go through the shared
client so every screen refreshes (`queryClient.ts`); no per-site
invalidation.

**D3. A closed Goal reads as closed.** Its block shows an **Achieved** or
**Missed** pill (with the date) in place of the progress pill, and hides
the countdown switch, Close, and "Plan it". The measure chart, Checkpoints
and links stay, read-only as they already are. The countdown (147c)
already skips closed Goals; confirm it still does.

**D4. The Overdue row goes somewhere.** In `AlertZone.tsx` each Overdue
Goal row becomes a `Link` to `/areas/{area_id}` (the row already has the
`›` chevron and `area_id` is in `OverdueGoalRow`), so "no road left" leads
to the Close button.

## Tests

- `tests/test_161_close_goal.py`: both routes write the right column and
  return the status; second close of either kind is 409 and writes
  nothing; Open-ended is 409 (and the `core.goals` guard is hit directly);
  unknown/deleted is 404; a body field is 422. After Achieved the Goal's
  earned XP appears in `/economy/growth`; after an early Missed its
  Forgone is dated at `target_date`, not today. Prove each by mutant
  (drop the core guard; swap the two calls; return ok on the second close).
- `tests/test_web_api_contract.py` covers the new client calls.
- Playwright (MSW): the sheet's confirm is disabled until a choice; both
  paths post to the right URL; a closed Goal shows its pill and no Close.
- verify-lifeview journey on an isolated instance: create a dated measured
  Goal, close it Missed from the Area page, see the pill; the Overdue row
  on Today links to the Area page. Screenshots in both themes.
- Gate: a green full `scripts/verify-all`.

## Out of scope

- An undo or a Correction for a close.
- Closing from the bot or from a Check-in answer.
- The Open-ended Review's "abandon".

## Outcome (2026-11-30, implementing agent; the orchestrator re-verifies)

Built to the spec. Commits: the two routes + core guard + widget fields, the
sheet / pill / Overdue link, and a `close-goal` verify-lifeview journey.

**Deviations**
- `tests/test_147b_convert.py::test_refuses_a_closed_goal` and
  `tests/test_level_fold_wiring.py::test_mark_missed_on_an_open_ended_goal...`
  closed an Open-ended Goal through `mark_*`, which the new core guard now
  refuses. The first closes the row with SQL instead; the second now asserts
  the refusal and that the fold does not move.
- `GET /widgets/goal-progress` gains `target_date` and `closed_on` (the pill
  needs the date; the spec's D3 implied it).
- The Overdue row's name is the `Link`, not the whole `<li>`, matching the
  Held row beside it.
- The Playwright suite and `scripts/verify-all` bind :4173, which this task
  was told never to use. The e2e run below used a throwaway copy of the
  config on :4391 (deleted). A full `scripts/verify-all` was NOT run; the
  orchestrator must run it.

**Mutants** (`tests/test_161_close_goal.py` unless noted; each restored)
| Mutant | Failing test |
|---|---|
| core guard dropped from both functions | `test_an_open_ended_goal_is_409_through_the_route[*]`, `test_core_refuses_an_open_ended_goal_directly[*]` |
| routes call each other's function | `test_achieved_writes_achieved_at_only`, `test_achieved_earns_xp_on_the_day_it_is_closed` |
| `mark_achieved` writes `missed_at` | same two |
| 409 swallowed into `{"ok": true}` | `test_a_second_close_is_409_and_writes_nothing[*]`, `test_an_open_ended_goal_is_409_through_the_route[*]` |
| Missed forgone dated today, not `target_date` | `test_an_early_missed_forgone_is_dated_at_target_date_not_today` |
| soft-deleted Goal not 404 | `test_unknown_and_deleted_goals_are_404[*]` |
| body `extra="forbid"` -> ignore | `test_a_body_field_is_422[*]` |
| `closed_on` dropped from goal-progress | `test_goal_progress_carries_the_target_date_and_the_day_it_was_closed` |
| (web/tests/e2e/close-goal.spec.ts) Overdue row not a link | `an Overdue Goal row on Today links to its Area page` |
| Close shown on a closed Goal | `a closed Goal shows its pill and no Close...` (light, dark) |
| Confirm enabled with no choice | `Confirm is disabled until a choice...` |
| achieved/missed URLs swapped | `achieved posts to...`, `missed posts to...`, `a refused close shows...` |

**Ran, green:** `scripts/check.sh` (ruff, all pytest, tsc, oxlint, privacy
scan); Playwright chromium + mobile projects, 647 passed, no screenshot
baseline changed (firefox/webkit not run); journey `close-goal` on iPhone 13
light and iPhone SE dark, evidence in
`.verify-runs/evidence/2026-12-01T01-23-11-677Z-close-goal-iPhone13-light` and
`...01-23-17-780Z-close-goal-iPhoneSE-dark`.

## Acceptance (orchestrator)

- Own mutants: dropping only `mark_missed`'s open-ended guard (with the old
  `target_date` None-check restored so it cannot crash) fails three tests on
  the refusal itself; a route answering `ok` on a 409 and the missed route
  calling `mark_achieved` each fail. Dropping `on_backfill` from
  `mark_achieved` survives: since 125 it only regenerates the coaching
  note, and no test covered it before 161 either. Not held against 161.
- Screenshots read: the sheet (SE dark) and the closed pill (13 light).
- verify-all PASS 46 at 8574086 (the new close-goal journey runs in both
  device/scheme pairs).
