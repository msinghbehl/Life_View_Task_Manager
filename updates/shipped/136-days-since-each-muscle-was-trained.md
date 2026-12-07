# 136 — Days since each muscle was trained

Status: closed 2026-11-28 — merged into [158](../backlog/158-gym-polish-bundle.md)
Batch: gym ideas from openGym (128–136), later

Next to coverage's weekly sets per muscle, show how many days ago each
muscle last got a logged set. A plain fold over the set log.

Deliberately **not** openGym's fatigue/recovery model: their own
`docs/dev/FATIGUE_SETS_MODEL.md` records that its first version showed a
rotating split as permanently fatigued for months. "Days since" can't be
wrong that way.
