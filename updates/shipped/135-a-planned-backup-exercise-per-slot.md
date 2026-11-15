# 135 — A planned backup exercise per Slot

Status: wontfix — closed 2026-11-14 (backlog triage): superseded by 152
Batch: gym ideas from openGym (128–136), later

A Slot may name a backup exercise. When the machine is taken, one tap swaps
it in for this Session and keeps the Slot's sets and reps. Builds on ticket
123's "not available at my gym" flags. Borrowed from openGym's
`routine-backups.js`.

Open question for the spec: the swap must record which exercise was
actually done, so coverage credits the right muscles. That likely means
`logged_set.exercise_id` (a migration), and the frozen prescription
(LVTM-0032) must stay untouched.

## Closed — 2026-11-14 (backlog triage)

Superseded by [152](../shipped/152-swap-an-exercise-you-already-logged.md).
Its open question, recording which exercise was actually done so coverage
credits the right muscles, is answered there: "Just this session" changes
that Session's `prescribed_set.exercise_id`, the logged sets hang off it,
and the Slot (and the frozen prescription of every other Session) is
untouched. No `logged_set.exercise_id` migration was needed. What is left,
a pre-picked backup per Slot, saves one search; not worth a column.
