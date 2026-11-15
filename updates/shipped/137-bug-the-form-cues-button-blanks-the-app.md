# 137 — bug: the ⓘ form-cues button blanks the whole app

Status: shipped — fixed in 7961d66, live since the 137–146 ship (moved 2026-11-14 backlog triage)
Batch: first live gym session feedback (137–143)
Found by: the user's first real session, 2026-11-09 ("Info button doesn't work")

## What happened

Tapping ⓘ on any exercise threw `e.filter is not a function` and React
unmounted the root: the phone showed only the ambient ground.

**Root cause.** `GET /exercises/{id}` returns `muscles` as
`{"primary": [...], "secondary": [...]}` (`core.training.exercises.muscles_for`).
`web/src/lib/trainingApi.ts` typed it as `{ muscle, role }[]`, and
`ExerciseInfoSheet.buildFacts` called `.filter` on it. Every MSW fixture
used the client's wrong shape, so the mocked e2e suite stayed green. The
first drive of the real server reproduced it (evidence:
`.verify-runs/evidence/2026-11-10T02-42-50-137Z-explore-train/`).

## Fix

- The client type now says what the server sends; `buildFacts` reads
  `muscles.primary` / `muscles.secondary`. The four fixtures that encoded
  the wrong shape are corrected.
- `ScreenErrorBoundary` wraps the route table, keyed on the path: a render
  that throws costs one screen with a "Go back" button, never the app.

## Proof

- `npx playwright test exerciseInfoSheet training`: 121 passed.
- Real server (`verify-lifeview`, iPhone 13): ⓘ opens the sheet with cues and
  "Primary muscles: Quadriceps", no page errors
  (`.verify-runs/evidence/2026-11-10T02-55-08-367Z-prove-137-138/`).

## The structural gap this exposed (owned by 142)

A mock that copies the client's beliefs can't catch a contract break.
142 makes the training fixtures' base payloads JSON files, checked by pytest
against the shape the real routes return, so a fixture cannot drift from the
server again.
