# 01 — Domain model: Task vs. To-do vs. Goal vs. Habit/Streak

Status: resolved
Type: wayfinder:grilling
Assignee: msinghbehl (agent session 2026-08-16)

## Question

What precisely distinguishes a **Task**, a **long-standing To-do**, a
**Goal**, and a **Habit/Streak** in this system?

Specifically:
- Does a Goal have its own entity with a target date and an
  auto-computed "days remaining" counter, or is it a Task with special
  fields?
- What makes something a Habit/Streak — a recurring daily/weekly
  commitment tracked as consecutive completions? How is a streak defined
  to break (miss one day = reset to zero? grace period? do weekly habits
  skip weekends?)?
- How do these relate to Task_IQ's existing `Type` enum (Task/Idea/Note)
  — does it carry forward, get extended, or get replaced?
- Does "long-standing to-do" need to be its own type, or is it just a
  Task without a due date?

This decision is foundational: the Categorization ticket, Backend & Data
Architecture ticket, Web UI & Views ticket, and Telegram Bot Evolution
ticket are all blocked on it.

## Comments

### Resolution — 2026-08-16 (grilling session)

Fourteen decisions, in the order they were taken. The full glossary form
of this lives in [CONTEXT.md](../../CONTEXT.md); this comment records the
decisions and the reasoning, including the options rejected.

#### Entities

**D1 — Goal and Habit are separate first-class entities, not new values in
the Item `Type` enum.** The load-bearing difference: an Item carries *one*
status field, while a Habit inherently carries *many* completion records
over time (a streak is computed from them) and a Goal carries progress
toward a target. Rejected the single extended enum because it forces
nullable-column soup and overloads `Status` to mean something different
per type. Rejected a merged `Commitment` entity because countdown and
streak are genuinely different mechanics.

```
Item      { id, type: Task|Idea|Note, title, category, priority,
            due_date?, due_time?, status, created_at }
Goal      { id, title, category, kind: Dated|OpenEnded,
            start_date, target_date?, review_interval?, next_review_date?,
            target_value?, current_value?, unit?,   # see note below
            status, slip_count, previous_target_dates[] }
Habit     { id, title, category, schedule_kind, weekdays[]|per_week_target,
            state: Active|Paused, best_streak }
HabitLog  { habit_id, date }                     # domain truth
GoalLink  { goal_id, entity_type, entity_id }    # many-to-many
Ledger    { ts, source_type, source_id, event, xp_delta }   # economy truth
```

> **Amended by [13 — Measured Goals](./13-measured-goal-reading-log.md) D1/D2.**
> `Goal.current_value` is **removed**: a measured Goal owns an append-only
> `Reading` log and its current value is folded from it
> ([LVTM-0011](../../docs/adr/0011-measured-goals-fold-a-reading-log.md)). Two
> fields join it — `start_value` and `measure_kind: sum | level`. Read the
> Goal row as:
>
> ```
> Goal     { …, target_value?, start_value?, unit?, measure_kind? }
> Reading  { id, goal_id, amount, date, note?, created_at, deleted_at? }
> ```

**D2 — "Long-standing to-do" is not a stored type.** It is an Open Task
with no due date. Task_IQ already splits on *commitment* (Task = will do,
Idea = might do); "long-standing" is a point on the *date* axis, not a new
point on the commitment axis. Surfaced by an "Open Loops" view filtering
`type=Task AND status=Open AND due_date IS NULL`, sorted `created_at ASC`
so genuinely old ones float up. Rejected an explicit `horizon` field and a
fourth Item type — both add a classification the bot can get wrong, for no
gain over a null date.

**D14 — `Promote` generalises; the source Item is preserved.** Idea →
Task | Goal | Habit, and Task → Habit (when a one-off turns out to be
recurring). The source Item takes status `Promoted` and keeps a link to
what it became — never rewritten or deleted, matching **ADR-0004**
(soft-delete only, nothing is destroyed), which is hereby carried forward
explicitly rather than dropped. This keeps Telegram as the fast capture
surface: "I should really run more" is captured as an Idea by text, then
promoted to a Habit in the web UI where the schedule can be set.

Consequence: Task_IQ's `Type` enum (Task/Idea/Note) **carries forward
unchanged**. The load-bearing split *Task = will do, Idea = might do,
Note = just know* survives intact.

#### Goals

**D3 — Progress resolves down a fixed ladder**, not a per-goal configured
measure:

```
if target_value:      current_value / target_value      # ← wrong; see below
elif linked Tasks:    done / total
else:                 binary (Active / Achieved)
```

One optional numeric measure covers "Save $10k by Dec"; the middle rung
covers "Get promoted by EOY"; the floor covers "Run a half marathon".
Rejected milestones-only (forces fake milestones onto numeric goals) and a
declared measure type (three progress subsystems plus a setup choice every
time).

> **The top rung was a live bug, fixed by
> [13](./13-measured-goal-reading-log.md) D2.** `current_value / target_value`
> reports a 197.5 lb weigh-in against a 180 lb target as **110% complete**
> while you are still 17.5 lbs away — it assumes progress runs upward from
> zero. Adding a `start_value` fixes it and makes ascending and descending
> Goals one formula:
>
> ```
> if target_value:      (current − start_value) / (target_value − start_value)
> elif linked Tasks:    done / total
> else:                 binary (Active / Achieved)
> ```
>
> **The ladder itself is untouched**, and so is this decision's rejection of a
> declared measure *type*: 13's `measure_kind` is one boolean *inside* the top
> rung selecting a fold (`sum` or `level`), not a fourth rung and not a choice
> about which rung applies. `current` is folded from the Reading log, never
> stored.

**D4 — Tasks and Habits link to Goals many-to-many** via a join table.
*(User overrode the recommended single nullable parent.)* Rationale
accepted: one gym habit genuinely serves a fitness goal and a stress goal
at once. **Attribution rule, recorded explicitly so it is not ambiguous
later: a Task linked to two Goals counts toward both percentages.** The
numbers are therefore not a partition of effort — deliberate, but the UI
must not imply otherwise.

Habits may link to Goals, but per D3 habit adherence does **not** feed the
percentage; the link exists so a Goal page and a domain view can show
which habits serve which goal.

**D9/D10 — Two kinds of Goal.** `kind = Dated | OpenEnded`.

- **Dated** carries a required `target_date`. The countdown runs down and
  then negative. At zero the Goal becomes **Overdue** — still Active,
  pinned to the top of the dashboard, daily-nudged (not the once-daily
  Digest) — until answered with Achieved, Extend, or Missed. Nothing ever
  auto-closes; rejected auto-marking Missed at midnight because a goal you
  were two days from hitting should not be recorded as a failure while you
  sleep.
- **OpenEnded** exists because some goals genuinely cannot have a
  decidable date *(user amendment)*. A deadline's real job is forcing a
  reckoning at a known moment, so the substitute is a **review cadence**:
  `review_interval` (default 30d) and `next_review_date`. On that date the
  Goal demands a check-in — log progress, set a date now that you can, or
  abandon. Missing two reviews flags it **Stalled**. Converts to Dated at
  any time; one-way, one field.

`start_date` is carried on both (defaults to creation) so a numeric Goal
can derive an on-track/behind signal later.

**D11/D12 — Overdue penalty: structure and economy, layered.** *(User
amended the recommendation toward a game-style progression system.)* The
two mechanisms do different jobs and both are kept:

- **Structure (prevents zombie goals):** every extension requires a new
  date *and* a written reason, and increments a permanent `slip_count`
  displayed on the Goal forever, with `previous_target_dates[]` making
  slippage visible. After the **third** extension, Extend is removed —
  Achieved or Missed are the only remaining moves.
- **Economy (motivates):** XP is lost on overdue and on extension. See
  the Progression section below.

XP alone cannot do the structural job: you can cheerfully eat a −20 XP hit
and extend the same goal forever. Rejected making an overdue Goal burn
shields from its linked Habits — that punishes gym attendance for a
planning failure and tangles two economies that are far easier to reason
about apart.

#### Habits and streaks

**D5 — Two schedule kinds only**: a weekday set (daily = all seven
selected) or N-per-week. **The streak's unit is the habit's own period,
not days** — a weekday-set habit streaks in consecutive scheduled days, an
N-per-week habit streaks in consecutive weeks hitting quota. This is what
answers the ticket's "do weekly habits skip weekends?" question: weekends
are simply not scheduled, so there is no exemption logic to write. One
completion per habit per date. Rejected daily-only (a 3×/week gym habit
would show four misses a week) and RRULE (a whole subsystem, and streaks
over arbitrary recurrences are hard to define).

**D6 — Strict reset, plus Pause, plus permanent Best.** A missed period
resets the current streak to zero, with no automatic forgiveness — a
streak you cannot lose motivates nothing. `best_streak` is kept forever so
losing 23 days does not erase having done 23 days. A Habit can be
explicitly **Paused** (holiday, injury): paused periods are never due, so
they neither break nor extend the streak — this is honest bookkeeping,
distinct from forgiveness. **A period breaks the streak only once it has
closed**: today's uncompleted daily habit breaks nothing until midnight;
this week's 1-of-3 breaks nothing until Sunday ends.

**D7 — Earned shields** *(user amendment to D6)*. A shield cushions one
missed period. Earned **per-Habit** at current-streak 10, 25, 50, 100, and
every 100 thereafter — each costs more than the last. **Hold at most 2**;
reaching a threshold while already holding 2 grants nothing. The cap is
load-bearing: an uncapped earn rule eventually makes a long streak
unbreakable, which destroys the tension that makes a streak work. On a
real break, streak → 0 and thresholds restart at 10.

**D8 — Shields auto-spend at period close, announced, with their own
mark.** Manual spending has a nasty failure mode (you forget, the streak
dies, an unused shield sits in the bank). The heatmap renders a shielded
period as a **distinct shield mark, not a completion** — the record stays
honest and completion stats stay trustworthy. **The streak is held, not
advanced**: you did not do the thing, so the count must not climb; but it
must not die either. That is precisely what a shield is.

```
Sun 23:59 — week closed, 2 of 3 runs
⛡ Shield spent. Streak held at 30 weeks. 1 shield left.

heatmap:  ■ ■ □ ■ ⛡ ■ ■
streak:   30 → 30 (held), not 31
```

#### Progression

**D13 — Append-only ledger with deltas baked in at award time.** XP total
and level are *derived* by folding the ledger — the same principle already
applied to streaks in D1/D6. Baking the delta means retuning the curve
later affects **future events only**; you never wake up three levels lower
because a rule changed. Rejected read-time pricing for exactly that
reason, and a mutable counter because it has no history to reconcile
against and no activity feed to render.

`HabitLog` and the ledger are kept **separate**: HabitLog is *domain
truth* (did I go to the gym), the ledger is *economy truth* (what that was
worth). Same moment, two different facts — conflating them means retuning
the economy corrupts the attendance record.

**Deliberately left unspecified here.** This ticket fixes only that the
progression subsystem exists, that it is global and single-number, what
emits events, that it is ledger-backed, and that it layers on top of the
structural rules rather than replacing them. The level curve, earn rates,
penalty magnitudes, and whether levels can be lost are a full session's
work — filed as
[09 — Progression system: XP, levels & penalties](../backlog/09-progression-xp-levels.md).

#### Carried-forward decisions from Task_IQ

- **ADR-0004** (soft-delete only, stable non-reused IDs) — carried forward
  explicitly. Reinforced by D14 (Promote preserves the source) and D13
  (append-only ledger).
- **ADR-0003** (no LLM-decided notification timing) — untouched by this
  ticket; the overdue daily nudge and habit period-close announcements are
  deterministic, scheduler-driven, consistent with it. Formally reopened
  or reconfirmed by
  [07 — Notifications & motivational-nudge evolution](../backlog/07-notifications-motivational-nudges.md).
- **ADR-0001** (Sheets as datastore) — superseded by this effort;
  replacement decided in
  [03 — Backend & data architecture](../shipped/03-backend-data-architecture.md).
