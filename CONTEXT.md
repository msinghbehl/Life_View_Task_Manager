# Life View Task Manager

A personal, single-user hub for tasks, goals, and habits.

This glossary is **self-contained** — it is the whole vocabulary, nothing to
look up elsewhere. The `Item` half originated in the predecessor project
Task_IQ and is inlined here unchanged; inherited *decisions* (as opposed to
language) are indexed with their current status in
[docs/adr/README.md](./docs/adr/README.md).

Filled in as wayfinder tickets resolve. Current source:
[01 — Domain model](./updates/shipped/01-domain-model-task-goal-habit.md).

## Language

### Captured things

**Item**:
Any single thing you capture, normally by texting the bot. Every Item is
exactly one of three types: a **Task**, an **Idea**, or a **Note**. Carried
forward unchanged from Task_IQ.
_Avoid_: entry, record, thing, todo (when used generically)

**Task**:
An Item with a concrete action you intend to complete.
_Avoid_: todo, action item (as separate concepts)

**Idea**:
An Item you might act on later but haven't committed to.
_Avoid_: thought, someday

**Note**:
An Item that is a fact to remember for reference — never "done".
_Avoid_: memo, reference

The load-bearing split: **Task = will do, Idea = might do, Note = just know.**

**Open Loop**:
An Open **Task** with no due date — what you'd informally call a
"long-standing to-do". *Not a stored type*: it is a derived view over
dateless Tasks, sorted oldest-first so genuinely long-standing ones surface
themselves.
_Avoid_: long-standing to-do, someday task, backlog item (as stored types)

**Promote**:
Turning a captured Item into something you've committed to: Idea → Task,
Idea → Goal, Idea → Habit, or Task → Habit. The source Item is never
rewritten or deleted — it takes status `Promoted` and keeps a link to what
it became. Capture stays fast in Telegram; the web UI supplies the schedule
or target date the new entity needs.

### Commitments

**Goal**:
An outcome you are steering toward, with its own entity — *not* a Task with
extra fields. Every Goal is one of two **kinds**.
_Avoid_: objective, target (as separate concepts), milestone

**Dated Goal**:
A Goal with a required **target date**, which drives a countdown.
_Avoid_: deadline goal

**Open-ended Goal**:
A Goal whose date genuinely cannot be decided. In place of a deadline it
carries a **review cadence** — a deadline's real job is forcing a reckoning
at a known moment, and a repeating review does the same job repeatedly.
Converts to a Dated Goal the moment a date becomes decidable.
_Avoid_: ongoing goal, undated goal, aspiration

**Review**:
The scheduled check-in an Open-ended Goal demands (default every 30 days):
log progress, set a date, or abandon. Two missed reviews flag the Goal
**Stalled**.

**Overdue**:
Where a Dated Goal sits once its target date has passed un-achieved. It
stays Active, pins to the top of the dashboard with a daily nudge, and its
countdown runs negative. Nothing auto-closes — it waits to be answered with
Achieved, Extend, or Missed.

**Extend**:
Moving a Goal's target date. Always costs a written reason, increments the
permanent **slip count**, and records the previous date. Allowed three
times; after the third, only Achieved or Missed remain.
_Avoid_: reschedule, push back

**Slip count**:
How many times a Goal has been extended. Permanent and displayed on the
Goal forever.

**Habit**:
A recurring commitment tracked by consecutive completions, with its own
entity and its own completion log. Its **schedule** is either a set of
weekdays (daily = all seven) or a target number of times per week.
_Avoid_: routine, recurring task, repeating todo

**Period**:
The unit a Habit's schedule and streak are counted in — a scheduled *day*
for a weekday-set Habit, a *week* for an N-per-week Habit. Because
non-scheduled days are not periods, a weekday Habit can never be broken by
a weekend.

**Completion**:
A record that a Habit was done on a given date. At most one per Habit per
date. This is *domain truth*, kept separately from what it was worth in XP.

**Streak**:
The number of consecutive completed **periods** for a Habit. Always derived
from the completion log, never stored as a mutable counter. A period breaks
a streak only once that period has *closed* — today's undone daily habit
breaks nothing until midnight. A break resets the streak to zero; there is
no automatic forgiveness.

**Best**:
A Habit's highest streak ever reached. Kept forever, so losing a streak
never erases having achieved it.

**Shield**:
An earned cushion that absorbs one missed period. Earned per-Habit at
streak 10, 25, 50, 100 and every 100 thereafter — each costs more than the
last — and you may hold at most **two**, so a streak always stays losable.
Spent automatically when a period closes short, announced when it happens.
A shielded period shows as its own mark in the calendar, never as a
completion, and the streak is **held, not advanced**.
_Avoid_: freeze, grace period, streak saver

**Pause**:
Explicitly suspending a Habit (holiday, injury). Paused periods are never
due, so they neither break nor extend a streak. Distinct from a Shield: a
Pause means nothing was ever expected, a Shield forgives something that
was.

### Cross-cutting

**Category**:
The life-area something belongs to — an axis independent of type, shared by
Items, Goals, and Habits. Carried forward from Task_IQ pending
[02 — Categorization](./updates/backlog/02-categorization-life-domain-taxonomy.md).
_Avoid_: label, tag, area (as separate concepts)

**Progression**:
The global XP and level economy — one number for the whole system. Backed
by an append-only **ledger** and layered *on top of* the structural rules
(slip count, extension cap), never replacing them. Tuning is open; see
[09 — Progression system](./updates/backlog/09-progression-xp-levels.md).

**Ledger**:
The append-only record of XP-worthy events, each carrying the delta as
priced at the moment it was awarded. XP total and level are derived by
folding it, so retuning the economy affects future events only and never
retroactively moves your level. This is *economy truth*, deliberately
separate from the Habit completion log's *domain truth*.

## Relationships

- Every **Item**, **Goal**, and **Habit** has a stable ID, assigned at
  creation, never reused or changed (carried forward from **ADR-0004**)
- An **Item** is exactly one of **Task**, **Idea**, or **Note**
- A **Task** moves `Open → Done`; any Item may become `Promoted` (keeping a
  link to what it became) or `Deleted` (soft-delete — the row stays)
- **Tasks** and **Habits** link to **Goals** many-to-many; most link to
  none. A Task serving two Goals counts toward **both** their percentages,
  so Goal progress is not a partition of effort
- A **Goal**'s progress resolves down a fixed ladder: its numeric measure
  if it has one, else the share of its linked Tasks that are Done, else
  simply Active/Achieved. **Habit** adherence does *not* feed the
  percentage — habits are linked to a Goal to show what serves it
- A **Habit** owns many **Completions**; its **Streak** and **Shields** are
  both derived from them plus its schedule
- Everything that earns or loses XP appends to the **Ledger**; nothing
  mutates an XP total directly

## Flagged ambiguities

- "Goal" was initially used loosely for both dated targets and open-ended
  ambitions — resolved: both are **Goals**, distinguished by **kind**
  (Dated vs Open-ended), because they share progress, category, and links
  and differ only in what forces the reckoning.
- "Streak freeze" and "pause" were conflated while grilling — resolved as
  two distinct concepts: a **Shield** forgives a miss, a **Pause** means
  nothing was due.
