# 134 — A new best rides the Session's finish receipt

Status: closed 2026-11-28 — merged into [158](../backlog/158-gym-polish-bundle.md)
Batch: gym ideas from openGym (128–136), later

When finishing a Session sets a new best e1RM for an exercise
(`core.training.progression_e1rm.exercise_pr_e1rm`), `SessionFinished`
says so. It is caused by a write, so it rides that write's receipt
(LVTM-0015) and needs no push. Display only; the e1RM stays out of the
progression rule.
