# 135 — A planned backup exercise per Slot

Status: needs-spec
Batch: gym ideas from openGym (128–136), later

A Slot may name a backup exercise. When the machine is taken, one tap swaps
it in for this Session and keeps the Slot's sets and reps. Builds on ticket
123's "not available at my gym" flags. Borrowed from openGym's
`routine-backups.js`.

Open question for the spec: the swap must record which exercise was
actually done, so coverage credits the right muscles. That likely means
`logged_set.exercise_id` (a migration), and the frozen prescription
(LVTM-0032) must stay untouched.
