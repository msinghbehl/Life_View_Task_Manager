# 148 — Finish sits beside the rest timer, so it gets tapped for the timer

Status: backlog
Batch: second live gym session feedback (148–151)
Found by: the user's second real session, 2026-11-12 (live session 2, Card B)

## Why

> "the rest timer is all the way down from the first exercise log or view so
> it's hard to know it's there and it had the finish button next to it, which
> i thought is to finish the rest timer but it actually finished the session
> and i couldn't log back in"

Live evidence: session 2 has **1 of 18** sets logged (Leg Press set 1) and
`finished_at` 14:49Z, ten minutes after it opened. The user logged the other
13 sets on paper (they are re-entered by 149/150 once those ship).

Root cause, read off `OpenSession.tsx`: the sticky **bottom** footer holds
`N of M sets`, the `RestTimer` pill and a large green **Finish** button, in
that order. Finish ends the Session in one tap and never checks for unlogged
sets. The set sheet opens from the bottom, the eye is on the exercise near
the top, and the only big target near the timer is Finish.

# Implementation spec

## Decisions (orchestrator, from the user's report)

- **D1. The rest timer moves to the top.** A sticky bar directly under the
  header holds `N of M sets` and the rest timer. While running, the figure is
  large (the page's biggest number, JetBrains Mono, `.num`) with `+30 s` and
  a tap-to-skip, as today. `idle` shows only the count. Nothing else is in
  this bar: no action that ends anything.
- **D2. Finish moves to the end of the list.** After the last
  `ExerciseBlock`, as a full-width button. It is no longer sticky.
- **D3. Finishing early asks first.** If `logged_sets < prescribed_sets`, the
  first tap changes the button to "Finish with N sets not logged? Tap again"
  (the two-step pattern `EditSetSheet`'s Remove set already uses). The second
  tap within that state finishes. Any other interaction (logging a set,
  scrolling away is fine to ignore) resets it. With every set logged, one tap
  finishes.
- **D4. Copy.** Never "Finish" on anything inside the timer. The timer's own
  buttons read `Skip rest` / `Dismiss` / `+30 s` (aria-labels already do).

## Acceptance

- Playwright (MSW): the timer is in the top bar after logging a set; no
  element in that bar finishes the Session; Finish with unlogged sets needs
  two taps; Finish with all sets logged needs one. Update the visual
  baselines that change, and only those.
- **Mutation proof:** make the first tap finish (drop the guard) and watch the
  two-tap spec fail; move Finish back into the timer bar and watch the
  "nothing in the bar finishes" spec fail. Restore.
- Real server (`verify-lifeview`, iPhone 13): seed a Program, open a Session,
  log one set, screenshot the top bar with the timer running; tap Finish once
  and show the session is still open in the DB (`finished_at IS NULL`); tap
  again and show it finished. The 24×24 control probe stays green.
- Files stay under their pins (`tests/test_file_size_budget.py`).
