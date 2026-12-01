# 161 — Close a dated Goal: Achieved or Missed

Status: ready-for-agent (specced 2026-11-30)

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
