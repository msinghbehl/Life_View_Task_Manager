# LVTM-0038 — A Goal may serve one other Goal, one level deep: the Checkpoint

Decided 2026-11-14 in the grilling session for
[147](../../updates/backlog/147-make-the-gym-commitment-loud.md).
**Extends [LVTM-0019](./0019-a-goal-absorbs-what-serves-it.md)**, whose
serving things were Habits, Allowances and Tasks.

**A Dated Goal may serve exactly one other Goal (a Checkpoint), and a
Checkpoint has no Checkpoints of its own.** The physique Goal (due
2027-04-30) is served by five monthly Checkpoints, each a full Goal with its
own Readings, countdown, Extend and slip count, rendered inside the Goal it
serves.

Why one level: the user's plan is a long outcome split into months, and
nothing in it needs months split again. A tree would need cycle checks,
roll-up rules and recursive rendering for a case nobody has; one level is a
single nullable reference and an absorbing render. Why a link rather than
side-by-side Goals: without it the physique block cannot show its own months
(LVTM-0019), and the plan's structure would live only in the user's head.
The glossary used to avoid "milestone"; it still does: a Checkpoint is a
Goal, not a new kind.

## Amended 2026-11-14, same session: a Checkpoint is not a Goal row

The user then decided a Checkpoint's verdict is **judged automatically** at
its date (met/missed as a fold), never goes Overdue, never asks, cannot be
extended, and carries no Readings: a weight Checkpoint is a target on its
Goal's own Reading log, a strength Checkpoint reads the Gain fold
(LVTM-0039). With every Goal behaviour gone, a Checkpoint is stored as its
own row owned by a Goal (`goal_checkpoint`), not as a `goal` row with a
parent: the Overdue scan, the Check-in's Goal questions and the bot's list
of Measured Goals then cannot pick one up by accident. "One level deep"
becomes structural. The physique Goal itself becomes Dated and Measured by
the glossary's existing **convert** act (an open-ended Goal with no Readings
gains a date and a measure once), keeping its id and its links.
