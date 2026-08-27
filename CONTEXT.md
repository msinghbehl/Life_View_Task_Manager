# Life View Task Manager

A personal, single-user hub for tasks, goals, and habits.

This glossary is **self-contained** — it is the whole vocabulary, nothing to
look up elsewhere. The `Item` half originated in the predecessor project
Task_IQ and is inlined here unchanged; inherited *decisions* (as opposed to
language) are indexed with their current status in
[docs/adr/README.md](./docs/adr/README.md).

Filled in as wayfinder tickets resolve. Current sources:
[01 — Domain model](./updates/shipped/01-domain-model-task-goal-habit.md),
[02 — Categorization](./updates/shipped/02-categorization-life-domain-taxonomy.md),
[10 — Limits & allowances](./updates/shipped/10-limits-and-allowances.md),
[03 — Backend & data architecture](./updates/shipped/03-backend-data-architecture.md),
[04 — Telegram bot evolution](./updates/shipped/04-telegram-bot-evolution.md).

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
The unit a commitment's schedule and streak are counted in — a scheduled
*day* for a weekday-set Habit, a **7-day anchored week** for an N-per-week
Habit, and the `day`, `week` or `month` an **Allowance** is set to
(calendar-aligned, so a monthly one resets on the 1st). Because
non-scheduled days are not periods, a weekday Habit can never be broken by
a weekend.

Alignment is not one global setting: it follows whether the period must
reconcile against something outside the app
(**LVTM-0008**). A gym week reconciles against nothing, so it is anchored
to the day you started — start on a Wednesday and your week runs Wed–Tue,
counting immediately, never a squeezed first period. A dollar month
reconciles against paychecks, rent and statements, so it stays on the
calendar. Where a *fixed* week is needed — Allowance weeks, the heatmap —
it starts **Sunday**. Period boundaries use `America/Los_Angeles`, fixed
and recorded so "midnight" cannot drift across DST.

**Anchor**:
The weekday an N-per-week Habit's period grid is fixed to, set once at
creation and **never moved** — a **Pause** marks periods `paused` but does
not shift it. If the anchor moved, the period grid would slide underneath
the streak and the fold would stop being reproducible.
_Avoid_: start day, week offset

**Period outcome**:
What a period settles into once it **closes**: `met`, `failed`, `shielded`
or `paused`. This is the shared currency between Habits and Allowances —
each decides what produces each outcome (a Habit is `met` by a Completion,
an Allowance by closing within bound), and the Streak, Best and Shield
rules then run over the resulting sequence alone. That is why streaks are
written once without the two entities being merged.

**Completion**:
A record that a Habit was done on a given date. At most one per Habit per
date. This is *domain truth*, kept separately from what it was worth in XP.

**Streak**:
The number of consecutive `met` **periods**. Always derived from the
underlying log — Completions for a Habit, Entries for an Allowance — never
stored as a mutable counter. A period breaks a streak only once that period
has *closed*: today's undone daily habit, and today's not-yet-blown calorie
Cap, both break nothing until midnight. A break resets the streak to zero;
there is no automatic forgiveness.

**Best**:
The highest streak a Habit or Allowance has ever reached. Kept forever, so
losing a streak never erases having achieved it.

**Shield**:
An earned cushion that absorbs one `failed` period. Earned at streak 10,
25, 50, 100 and every 100 thereafter — each costs more than the last — and
you may hold at most **two**, so a streak always stays losable. Spent
automatically when a period closes `failed`, announced when it happens. A
shielded period shows as its own mark in the calendar, never as a
completion, and the streak is **held, not advanced**.

Pools are **per Habit and per Allowance, and strictly separate**: a blown
calorie day can never burn the shield protecting a gym streak. A shielded
Allowance period still records its **overshoot**, so writing off an evening
leaves a mark even when the streak survives.
_Avoid_: freeze, grace period, streak saver

**Pause**:
Explicitly suspending a Habit or an Allowance (holiday, injury). Paused
periods are never due, so they neither break nor extend a streak. Distinct
from a Shield: a Pause means nothing was ever expected, a Shield forgives
something that was.

**Allowance**:
A quantity tracked against a bound, per period — "how much am I still
allowed today". Its own entity, quantity-valued, with its own **Entry** log,
a **unit**, and a **direction** (**Cap** or **Floor**). Deliberately *not* a
Habit: a Habit is binary and known done the moment you log it, whereas an
Allowance carries a magnitude and stays indeterminate until its period
closes, because the next Entry can still blow it.
_Avoid_: limit, budget, quota, cap (as the entity name), allowance (as the
label you read daily — lead with the direction word instead)

**Cap**:
An Allowance with direction `at_most` — stay under the bound. Calories,
frivolous spend, minutes of short-form video. Abstinence is simply `Cap 0`,
where any Entry breaches.

**Floor**:
An Allowance with direction `at_least` — reach the bound. Protein, sleep,
steps. A Floor has no mid-period event; it can only settle at period close,
because you can always still eat more protein.

**Remaining**:
The live gauge, and the whole point of an Allowance: bound minus consumed,
answered at any moment rather than only at period close. Reads correctly
both ways — remaining allowance for a Cap, remaining to reach for a Floor.
Goes **negative and keeps counting** once a Cap is breached.

**Pace**:
A derived second line on Allowances whose period is longer than a day:
`Remaining ÷ days left`, i.e. today's share. Purely informational — never
breachable, never streak-affecting — and absent on daily Allowances, where
elapsed hours are noise. It exists because "$30 left" and "$30 left, and
it's only the 8th" are different signals.

**Entry**:
One append-only consumption row on an Allowance: amount, unit, date,
optional note. Direction-neutral by design, since for a Floor you are
contributing rather than consuming. **Not an Item** — it never enters the
capture inbox or the Open Loop view. One Entry may count **fully against
several Allowances** at once.

Append-only, but **voidable**: a mis-logged amount ($12 typed as $120) is
marked void rather than erased, and the fold skips it. Nothing is ever hard
-deleted, so the correction is visible in history instead of replacing it.
_Avoid_: consumption, transaction, log line

**Void**:
Marking a row as no longer counting, without removing it. The row keeps its
id and stays readable; every fold skips it. Applies to **Entries** and to
soft-deleted Items, Goals, Habits and Allowances — but never to the
**Ledger**, which is economy truth and immutable.
_Avoid_: delete, remove, undo

**Unit**:
What an amount is measured in, from a fixed code enum: `USD` (2 dp),
`POUNDS` (1 dp), `CALORIES`, `MINUTES`, `GRAMS`, `COUNT`. Unlike **Area**,
this is a genuine code enum rather than seed data — a unit carries
arithmetic and display semantics, so adding one is necessarily a code
change.

Each unit owns a **scale**, and every amount is stored as an integer count
of that unit's smallest increment: $12.00 is `1200`, 2.5 lbs is `25`
(**LVTM-0007**). The rule forbids *floats*, not *fractions* — you type and
read decimals; cents and tenths are storage detail. This matters because
**Remaining** is a fold over every Entry rather than a stored total, so
float drift would accumulate onto the number the product exists to show
you.

**Amount-plus-unit is one shared value type**, carried by Allowance bounds,
Entry amounts *and* Goal target/current values alike.

`GRAMS` is deliberately kept alongside US units: a US nutrition label lists
protein and fiber in grams, so it *is* the native unit here.

**Breach**:
Crossing a Cap. Fires **the moment you cross**, mid-period, because that is
the only moment a nudge can still change the outcome — but the streak
verdict still settles at period close. There is deliberately **no hard
stop**; nothing can stop you eating, so pretending otherwise would make the
gauge dishonest. The **overshoot** magnitude is recorded on the period,
while the breach itself is binary for streak purposes: $1 over and $100
over both break it.
_Avoid_: violation, overage, fail (as the event name)

### Cross-cutting

**Area**:
The life area something belongs to — an axis independent of type, carried
by every **Item**, **Goal**, **Habit** and **Allowance**, exactly one each,
always. Six ship by default — **Fitness**, **Financial**, **Work**,
**Career**, **Personal**, **Leisure** — but the list is *data, not a code
enum*: you can add, rename and retire Areas (see **LVTM-0003**). Replaces
Task_IQ's `Category`, and deliberately does not share its name, because
that column stays live throughout the phased cutover holding a different
eight-value list.
_Avoid_: category, domain, label, tag, life-area (as separate concepts)

**Work** / **Career**:
Two Areas, split deliberately. **Work** is current-job obligation —
externally set, always loud. **Career** is self-directed trajectory:
learning, side projects, networking, applications. Merged, career work
doesn't just lose to a busy week, it loses *invisibly*; its own Area is
what makes the loss noticeable.

**Unsorted**:
Not an Area but a *state of not having decided* — where the classifier
puts something it genuinely can't place (it is told it may abstain rather
than guess). Machine-reachable only: the web UI never offers it, so
anything created or edited by hand must choose a real Area. That, plus a
count on the dashboard, is what keeps it a queue that drains instead of
the junk drawer Task_IQ's `Other` became.
_Avoid_: other, uncategorized, misc

**View**:
A saved question over stored data — *not* a stored value. Nothing is ever
tagged with a view's name. Two kinds by what they ask:
**area views** (everything in one Area) and **time views** (Daily, the
dashboard — today's work and Open Loops drawn from *every* Area). Two
kinds by how they're built: six **bespoke** pages with Area-specific
widgets, and **generic** views you compose yourself.
_Avoid_: page, tab, screen, filter (as the concept)

**Progression**:
The global XP and level economy — one number for the whole system. Backed
by an append-only **ledger** and layered *on top of* the structural rules
(slip count, extension cap), never replacing them. Tuning is open; see
[09 — Progression system](./updates/backlog/09-progression-xp-levels.md).

**Ledger**:
The append-only record of XP-worthy events, each carrying the delta as
priced at the moment it was awarded **and the Area it came from, stamped
at that same moment**. XP total and level are derived by folding it, so
retuning the economy affects future events only and never retroactively
moves your level. The Area is the one place an Area is copied rather than
inherited — history can't be re-derived once the parent's Area is changed
or merged. This is *economy truth*, deliberately separate from the Habit
completion log's *domain truth*.

### Capture surface

**Operation**:
One write the classifier proposes from a single message. A message yields a
*list* of them, freely mixed — "gym done, $12 on lunch, call the dentist
friday" is a **Completion**, an **Entry** and an **Item** at once. The five
kinds are `Item`, `Entry`, `Completion`, `GoalProgress` and an action on an
existing row. Operations creating new rows land immediately; operations
naming an existing id wait for a confirming tap (**LVTM-0009**).
_Avoid_: command, intent, action (for the whole set — `action` means
specifically the id-naming kind)

**Receipt**:
The reply confirming a write, which always states the resulting figure —
logging $12 answers *"how much is left"* in the same breath. Not a read
command: it is the moment the gauge is most worth showing, so it costs
nothing to show it. This is why the bot needs so few read commands
(**LVTM-0009**).

**Unclassified**:
Raw captured text held after classification failed outright — the model was
unreachable or returned garbage twice. Its own state, and deliberately not
an **Item**: it is not yet known *what* it is, so filing it as a Note would
assert something untrue.

The sibling of **Unsorted**, and the pair is worth reading together:
*Unsorted* means we know what it is but not where it goes; *Unclassified*
means we do not yet know what it is. Both are machine-reachable only, both
are surfaced as a dashboard count, and both are queues that must **drain**.
The state exists because a dropped message used to cost a retyped thought
and now costs a wrong gauge or a broken streak.
_Avoid_: failed, error, pending, inbox

**Id prefix**:
How a reference names which entity it means, since five tables each carry
their own ids. A **bare number is an Item**; `G`, `H`, `A` and `E` prefix
**Goal**, **Habit**, **Allowance** and **Entry** — `done 4`, `done H3`,
`void E19`, `pause A5`, `extend G2`. Purely a reference convention over
per-table ids: storage is unchanged, and every table keeps
`INTEGER PRIMARY KEY AUTOINCREMENT`. Items keep the bare form because they
are by far the most-referenced, and because it lets the same command mean
the same thing in both bots during cutover.

## Relationships

- Every **Item**, **Goal**, and **Habit** has a stable ID, assigned at
  creation, never reused or changed (carried forward from **ADR-0004**)
- An **Item** is exactly one of **Task**, **Idea**, or **Note**
- A **Task** moves `Open → Done`; any Item may become `Promoted` (keeping a
  link to what it became) or `Deleted` (soft-delete — the row stays)
- **Tasks**, **Habits** and **Allowances** link to **Goals** many-to-many;
  most link to none. A Task serving two Goals counts toward **both** their
  percentages, so Goal progress is not a partition of effort
- A **Goal**'s progress resolves down a fixed ladder: its numeric measure
  if it has one, else the share of its linked Tasks that are Done, else
  simply Active/Achieved. **Habit** and **Allowance** adherence do *not*
  feed the percentage — they are linked to a Goal to show what serves it
- A **Habit** owns many **Completions**; its **Streak** and **Shields** are
  both derived from them plus its schedule
- An **Allowance** owns many **Entries**, and one **Entry** may count fully
  against **several Allowances** — consumption is no more a partition of
  spend than Goal progress is a partition of effort. This is what gives
  sub-allowances (Takeaways inside Frivolous) without any hierarchy
- An **Allowance**'s **Remaining**, **Pace**, period outcomes, **Streak**
  and **Shields** are all derived from its Entries plus its bound; nothing
  is stored as a running total. Periods are **independent** — no rollover —
  so a backdated Entry can only ever change the period it lands in
- Everything that earns or loses XP appends to the **Ledger**; nothing
  mutates an XP total directly
- An **Entry** always names at least one **Allowance**. Where an **Item**
  that cannot be placed falls back to `Unsorted`, an Entry has no such
  fallback — **Remaining** is a fold over Entries, so an unplaced one
  would not queue, it would make the gauge silently wrong. The bot asks
  rather than guessing, and never writes an Entry against nothing
- Every **Item**, **Goal**, **Habit** and **Allowance** carries exactly one
  **Area**, required. **Completions** and **Ledger** entries carry none of
  their own — they inherit from their parent, except the Ledger's stamped
  historical copy
- An **area view** shows what is tagged with that Area, *plus* what is
  linked to a **Goal** tagged with that Area — shown separately as
  *contributing*. This is how one thing reaches two Areas without a second
  tag: the Area says what kind of work it is, the Goal link says what
  outcome it serves
- An **Area** is a record (stable id, editable label, description,
  seeded), never a bare string. Its `description` is injected into the
  classifier prompt at runtime, which is what lets a newly added Area
  receive items

## Flagged ambiguities

- "Goal" was initially used loosely for both dated targets and open-ended
  ambitions — resolved: both are **Goals**, distinguished by **kind**
  (Dated vs Open-ended), because they share progress, category, and links
  and differ only in what forces the reckoning.
- "Streak freeze" and "pause" were conflated while grilling — resolved as
  two distinct concepts: a **Shield** forgives a miss, a **Pause** means
  nothing was due.
- "View" and "Area" were used interchangeably while charting the map —
  resolved as two separate things: an **Area** is stored on a row, a
  **View** is a saved question over rows. Many views can read one Area,
  and a view may span several. This is why wanting more views implies
  nothing about the Area list.
- **Daily** was listed alongside Fitness/Financial/Professional as if it
  were a fourth life area — resolved: it is a **time view**, drawing from
  every Area. Nothing is ever tagged `Daily`.
- "**Limit**" was the working name throughout charting, and survives in
  ticket titles and in 02's prose — resolved as **Allowance**, once the
  at-least direction turned out to be real. "Sleep limit: 7 h" reads as a
  ceiling when it means a floor, so the entity name had to survive both
  directions. Read any older "Limit" as "Allowance".
- **Habit** and **Allowance** were nearly merged into one entity carrying
  `direction` × `measure` — resolved as two entities sharing one
  **period outcome** vocabulary. What looked like a shared *entity* was
  really a shared *mechanism*: streaks and shields need only the outcome
  sequence, not the thing that produced it.

- **Currency was written as `GBP` throughout ticket 10** — sterling, in
  every example and in the Unit enum. Resolved as an outright error: the
  user is in the United States. Corrected to **`USD`** across the glossary,
  the map and tickets 01, 04 and 10, along with `KCAL` → **`CALORIES`**
  (what a US nutrition label says). Read any older `£` or `GBP` as `$` or
  `USD`.

- **Which week an N-per-week Habit streaks in was never specified** —
  ticket 01 said "consecutive weeks hitting quota" and `CONTEXT.md`'s
  "calendar-aligned" note attached only to **Allowance**. Resolved as an
  **anchored** week (**LVTM-0008**), because a fixed week would give a
  habit started on a Wednesday a 4-day first period still owing a full
  quota. Not a contradiction — a genuine hole.

- **"Re-tagging is web UI only" (02 D8) was stated more broadly than it
  could hold.** [04](./updates/shipped/04-telegram-bot-evolution.md) D1
  puts the proposed **Area** on screen before the write, so correcting it
  is structurally unavoidable — and Task_IQ already ships a
  `category N <value>` verb, making strict enforcement a *removal* rather
  than a non-addition. Resolved by **narrowing, not dropping**
  (**LVTM-0009**): correcting one thing's Area is *capture*; bulk sweeps,
  Area merges and draining `Unsorted` are *curation* and stay web-only,
  because curating means scanning first and Telegram is a poor list
  surface. Read 02 D8 as scoped to bulk curation.

- **"Sums" and "levels" were treated as one kind of number.** Ticket 10
  built **Entries** to add up, which is true of dollars, calories and
  minutes — and false of body weight, where each reading *replaces* the
  last and summing weigh-ins is nonsense. **Unresolved**, and owned by
  [13 — Measured Goals](./updates/backlog/13-measured-goal-reading-log.md).
  A Goal's `current_value` is already a level; nobody had noticed, because
  no example needed one until a weight tracker.
