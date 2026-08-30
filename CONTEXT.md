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
[04 — Telegram bot evolution](./updates/shipped/04-telegram-bot-evolution.md),
[05 — View grammar & widget kit](./updates/shipped/05-view-grammar-and-widget-kit.md).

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
stays Active, pins to the top of the dashboard, and its countdown runs
negative. Nothing auto-closes — it waits to be answered with Achieved,
Extend, or Missed.

It is also a **Check-in** question, but *not* a guaranteed daily one: it
competes for one of three capped slots on **stake**, so an aging Overdue
Goal fades from the push on its own, with no decay rule
(**LVTM-0015**). That is deliberate and follows **LVTM-0014** — 09 gave
overdue Goals no XP cost because the permanent **slip count**, the
3-extension cap and the dashboard pin already punish them. Structure
punishes; the notifier does not.

**Extend**:
Moving a Goal's target date. Always costs a written reason, increments the
permanent **slip count**, and records the previous date. Allowed three
times; after the third, only Achieved or Missed remain.
_Avoid_: reschedule, push back

**Slip count**:
How many times a Goal has been extended. Permanent and displayed on the
Goal forever.

**Measured Goal**:
A Goal carrying a numeric measure — a `start_value`, a `target_value`, a
**Unit** and a **measure kind**. This is the top rung of the progress
ladder; a Goal without one falls through to the share of its linked Tasks
that are Done, and then to plain Active/Achieved. It stores **no current
value**: that is folded from its **Readings** on every read
(**LVTM-0011**).
_Avoid_: numeric goal, quantified goal, tracker

**Measure kind**:
Whether a **Measured Goal**'s Readings add up or replace one another —
`sum` or `level`. Dollars saved and pages read are sums; body weight,
salary and a rep max are levels, where each reading supersedes the last and
adding them up is nonsense. The distinction is a **fold**, not a kind of
Goal: both produce a `current`, and one progress formula reads it.

Deliberately *not* inferable from the **Unit** — `USD` is a sum for money
saved and a level for net worth, `COUNT` a sum for pages and a level for a
rep max. Also deliberately not the same thing as an **Allowance**'s
**direction**: a bound is compared against, so `Cap`/`Floor` is real
data, whereas a target is interpolated toward, so ascending vs descending
falls out of the arithmetic's sign and needs no field.
_Avoid_: measure type, goal type, aggregation

**Reading**:
One append-only row on a **Measured Goal**: amount, date, optional note.
Carries **no unit of its own** — it inherits the Goal's, because it names
**exactly one** Goal and a second copy could only ever disagree. Voidable
like an **Entry**, never hard-deleted.

Deliberately **not an Entry**, despite the identical shape: an Entry is
*period-scoped*, driving **Remaining** against a bound inside a day, week or
month, while a Reading is *goal-lifetime-scoped*, driving a percentage
toward a target date with no periods at all. The same split that kept
**Habit** and **Allowance** apart (**LVTM-0004**). One event that is
genuinely both — "$500 into savings" — is captured as two operations from
one message, never derived one from the other.
_Avoid_: measurement, datapoint, weigh-in (that is the **Habit**), progress
entry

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
A derived second line saying what today's — or this week's — share is.
Purely informational everywhere it appears: never breachable, never
streak-affecting. It exists because "$30 left" and "$30 left, and it's only
the 8th" are different signals.

Two forms, same idea. On an **Allowance** whose period is longer than a day
it is `Remaining ÷ days left`, and it is absent on daily Allowances, where
elapsed hours are noise. On a **measured Goal** it is the *required rate*,
`(target_value − current) ÷ weeks left` — per week rather than per day,
because a Goal runs in weeks-to-months and "0.36 lbs today" is noise of the
same kind. Dated Goals only: an Open-ended Goal has no time left to divide
by, and needs none, because a **Review** is already its reckoning.

Goal Pace is deliberately derived rather than stored, and that is what makes
it honest — "about 2.5 lbs a week" was only ever true on day one, whereas a
folded Pace **steepens when you fall behind**.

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
Entry amounts *and* Goal target/start values alike.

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
tagged with a view's name. Mechanically a view is a **scope** plus the
**widgets** that read it, and it stores *nothing else* — no widget list, no
widget order, no ids (**LVTM-0010**).

Two kinds by what they ask, which turned out to be **one grammar with a
different axis pinned**: an **area view** fixes `areas` and lets each widget
choose its time; a **time view** (Daily, the dashboard) leaves `areas` open
and lets each widget fix its own time. Two kinds by how they are built: six
**bespoke** pages, which are hand-written components keyed to an Area's
stable id, and the **generic** layout every other Area and every user-built
view gets. Only user-built views are rows in a table; an area view is a route
derived from its **Area**.

A view is always addressable as a URL carrying its whole question, so an
unsaved ad-hoc question is a real thing you can bookmark. Saving one is
naming the URL you are already looking at.
_Avoid_: page, tab, screen, filter (as the concept)

**Scope**:
The one axis a view pins — a set of **Areas**, or all of them. The only
thing a view holds in common across its widgets, and the reason adding an
Area yields a working page with no configuration: the scope is the Area,
and everything else resolves from it.
_Avoid_: filter, context, selection

**Widget**:
One self-resolving component on a view. It carries its own
`{type, status, window, sort}` and asks its **scope** for everything
matching — "every Allowance in this Area" — rather than being told which
rows to show. Eight exist: `FilteredList`, `RemainingGauge`, `StreakPanel`
(one component for Habits *and* Allowances, since both streak over **period
outcomes**), `GoalProgress`, `MeasureChart`, `Heatmap`, `ProgressionBadge`
and `QueueCount`.
Logging an **Entry** is a sheet raised from a gauge, not a widget of its own,
because backdating and correction need a form.
_Avoid_: card, tile, module, block

**Pinned**:
A flag on an **Allowance**, **Habit**, **Goal** or **Area** row saying it
sorts first. Deliberately on the entity, never on a view — so one toggle
holds everywhere that entity appears, and so nothing about ordering has to
be stored per view. Unpinned things follow a computed urgency order
(breached first, then nearest to bound).
_Avoid_: favourite, starred, featured, priority

**Inbox**:
The single screen where **Unclassified** and **Unsorted** are drained,
Unclassified first. Deliberately **not a view**: it has no **scope**, which
is what stops `Unsorted` from becoming selectable as an Area anywhere in the
UI. Empty is its success state, and reads as such.
_Avoid_: triage queue, pending, review (as the screen name)

**Sweep**:
The optional bulk re-tag offered when you add an **Area** — the one
operation that overwrites correctly-classified data on a machine's
suggestion. Previewed grouped by the Area things would move *from*, opted
out per group, and applied under a single batch id so it undoes as a unit.
It cannot touch the **Ledger**, whose Areas are stamped at award time and
immutable, so it only ever rewrites present tagging, never history.
_Avoid_: bulk edit, reclassify, migration

**Progression**:
The global XP economy — one economy for the whole system, never one per
Area and never one per Goal. Backed by an append-only **Ledger** and
layered *on top of* the structural rules (slip count, extension cap),
never replacing them: **structure punishes, the economy rewards**
([LVTM-0014](./docs/adr/0014-structure-punishes-the-economy-rewards.md)).
XP is **growth measured from a baseline**, not a score — so there is no
lifetime total anywhere in the UI
([LVTM-0012](./docs/adr/0012-xp-is-windowed-growth-from-a-baseline.md)).
_Avoid_: score, points, gamification

**Growth**:
The headline XP figure: `Σ xp_delta` between a chosen **baseline** and now.
Always windowed and always shown with its `since` date — 30 days by
default, with 6-month, 1-year and all-time as other picks on the same
control. All-time is not a separate concept, only the window whose
baseline is the first Ledger row. Broken down **per Area**, which is the
load-bearing read: "your `Career` Area earned 4% of your growth this
month" is the fact the aggregate cannot state.
_Avoid_: total, score, lifetime XP

**Level**:
The high-water mark of the economy — `Best`, for XP. Folded from
**positive** deltas only, all time, so it is monotonic by construction and
**can never fall**; there is no demotion and no decay. The only unwindowed
figure in the system, and deliberately coarse: it moves a handful of times
a year so that each move is an event. The curve is quadratic over 100
levels (`A·n²`), expressing **progressive overload** — doing the same
amount next year as last visibly slows your leveling, because that is a
plateau. There are **no per-Area levels**.
_Avoid_: rank, tier, prestige

**Forgone**:
What consistency would have been worth — the XP of periods that were
**due and not met**, priced at the rate and weight in force *at that time*.
A counterfactual, never a Ledger row, and definable only where a schedule
said something was due. Distinct from a **loss**: a loss prices the
destruction of accumulated state, forgone prices the absence of activity.
A **Goal** or **Task** that fails registers here and nowhere else, because
neither banks anything before completion — *you can only lose what you
had*.
_Avoid_: missed XP, lost potential, penalty

**Weight**:
The effort multiplier on a Habit, Allowance, Goal or Task — `1` light,
`2` standard, `3` heavy. Multiplies an award that is otherwise priced **per
required completion**, never per period, so the same commitment expressed
as a weekday set or as N-per-week earns identically. Changes are recorded
with an `effective_from` date and **never overwritten**, because a mutable
weight would silently re-price what you forwent last March
([LVTM-0013](./docs/adr/0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md)).
_Avoid_: difficulty, multiplier, points value

**Coaching note**:
A short LLM-written commentary on a closed period, generated once at close
and **stored** — the second thing in this system written down precisely
because it cannot be re-derived, the Ledger's baked-in deltas being the
first. Its figures are *generated, not folded*, so it is rendered as
commentary beside the authoritative numbers, never as the number itself.
_Avoid_: summary, insight, recommendation

**Ledger**:
The append-only record of XP-worthy events, each carrying the delta as
priced at the moment it was awarded **and the Area it came from, stamped
at that same moment**. Read four ways, all folds and none stored:
**Level** (`Σ Δ>0`, all time), **Growth** (`Σ Δ` in window), **Lost**
(`Σ Δ<0` in window) and **Forgone** (the counterfactual). Retuning the
economy therefore affects future events only and never retroactively
moves your level. The Area is the one place an Area is copied rather than
inherited — history can't be re-derived once the parent's Area is changed
or merged. This is *economy truth*, deliberately separate from the Habit
completion log's *domain truth*.

### Capture surface

**Operation**:
One write the classifier proposes from a single message. A message yields a
*list* of them, freely mixed — "gym done, $12 on lunch, call the dentist
friday" is a **Completion**, an **Entry** and an **Item** at once. The five
kinds are `Item`, `Entry`, `Completion`, `Reading` and an action on an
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

### Notification surface

**Push**:
An unrequested interruption — the one genuinely scarce surface here, and the
only one this project rations. There are exactly **three** kinds, and that
number does not grow with the system: **Check-in**, **Last Call**,
**Reminder** (**LVTM-0015**). Everything else reaches you by **Receipt**, a
**Check-in line**, or the dashboard.

The test for the scarce tier is one question: *does this need an answer from
me?* Deliberately **not** importance — a level-up is important and needs
nothing back. Importance decides what is worth showing; only answerability
decides what is worth interrupting for.
_Avoid_: notification, alert, ping (for the whole set — these blur the four
surfaces back together)

**Check-in**:
The morning push, sent in a **window** of 08:00–11:00 and only when it has
content. Carries at most **three** answerable questions — ranked by what
stands to lose the most today — a `+N more →` link to `/inbox` for the rest,
fact lines (a spent **Shield**, a broken streak, a **Pace** projection, the
two queue counts), and a **Motivation** quote. On the 1st the quote is
replaced by the monthly **coaching note**, in full.
_Avoid_: digest, summary, daily — its predecessor was a *Digest*, which was
informational; this is a form you fill in

**Last Call**:
The evening push, in a window of 21:00–23:00, sent **only** when something
will close un-met tonight — an un-logged **Habit** period, an unreached
**Floor**. Carries the at-risk question and a **Motivation** clip. It exists
because a question about the *present* has exactly one useful hour: asked at
08:00 it is noise, since the day has not happened yet.
_Avoid_: evening digest, nightly reminder

**Reminder**:
The only push permitted to break the two scheduled windows, because it is
the only event neither caused by a write nor knowable at a fixed hour. Fires
**30 minutes** before a Task that has a date *and* a time, overridable per
Task in the web UI (**LVTM-0009**), carrying `[Done]` and `[Snooze]`. A
dated Task with no time gets nothing — the Check-in's day-ahead line already
covers it. ⚠️ Load-bearing since 03 D9 dropped Calendar: it no longer
*shares* the job of surfacing a timed Task, it is the only thing doing it.

**Window**:
A slot's delivery range rather than an instant. A run that misses its start
still sends inside the window; past it the slot is skipped **in silence**
and its questions reappear tomorrow, free, because **LVTM-0006** re-derives
them. The window is **also the quiet-hours rule** — nothing pushes outside
one — so no do-not-disturb setting exists.

**Motivation**:
Curated content that rides an existing push rather than being one — a quote
on every **Check-in**, a clip on every **Last Call**. A quote is the purest
*fact* in the system (it carries no information about your data), so under
**LVTM-0015** it can never push on its own.

Three sources, and the first is not a library at all: **derived history**
("47 days running — your best ever", "12 lbs down since March 4th"), which
is a fold, free, and impossible to exhaust. Then a **quote** repository and
a **clip** repository you add to. Clips store a Telegram `file_id`, not a
video — the bot re-sends by id forever, so the VPS grows no disk and takes
no new network dependency. Adding is **capture** (send it to the bot; video
needs no **Id prefix**, since nothing else here takes video); curating and
retiring are **web** (**LVTM-0009**).
_Avoid_: quote of the day, inspiration feed

**Shown log**:
The append-only record of which **Motivation** items have been sent.
Rotation is *unseen first, then least-recently-shown*, on a 30-day cool-down
that degrades to least-recently-shown when the pool is smaller than the
window. Deliberately not a `seen` column: that would be stored derived state
(**LVTM-0006**) and — worse — a flag needing a reset on every cycle. Unseen
means *absent from the fold*, which never needs resetting.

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
- A **measured Goal** owns many **Readings** and stores no current value at
  all. Its `current` is a fold — the **latest** live Reading for a `level`,
  `start_value + Σ` for a `sum` — and progress is
  `(current − start_value) / (target_value − start_value)`, one formula for
  ascending and descending alike (**LVTM-0011**). A **Reading** names
  **exactly one** Goal, unlike an **Entry**, which may name several
  **Allowances**: the M2M exists for containment, and Goals have none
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
  mutates an XP total directly — and no XP total is stored to mutate
- Only **pre-committed** things earn: a **Habit** period met, an
  **Allowance** period closed `met`, a **dated** Goal achieved, a **dated**
  Task completed, and streak milestones. A dateless Task, a captured Idea
  or Note, and a **Reading** earn nothing, because none of them has a
  schedule and therefore none has a **Forgone** twin (**LVTM-0013**). A
  dated Task earns only if its due date was set on an *earlier day* than
  its completion
- Only **streak-bearing** things can suffer a realized loss, priced as a
  share of what that streak banked. A spent **Shield** or a **Paused**
  period costs nothing at all, in either fold. **Goals**, **Tasks**,
  overdue and extensions cost **no XP** — they are punished structurally,
  by `slip_count`, `previous_target_dates[]` and the 3-extension cap
  (**LVTM-0014**)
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

- A **View** holds a **scope** and nothing else. Its **widgets** each
  resolve independently against that scope, carrying their own type, status,
  window and sort — which is why **Daily** can show today's due Tasks and
  dateless **Open Loops** at once, and why **Open Loop** needs no code of its
  own: it is one `FilteredList` widget
  (**LVTM-0010**)
- Only **user-built views** are rows. An **area view** is a route derived
  from its **Area** row, so creating an Area yields a populated page with no
  configuration; the six bespoke pages are components keyed to an Area's
  stable id, with the generic layout as fallback
- Retiring or merging an **Area** re-points every saved view referencing it,
  in the same transaction that re-tags the rows — so a saved view cannot be
  left pointing at something dead
- Every list response says **why** it is empty, because `[]` alone cannot
  distinguish an Area with nothing in it from a view asking about a retired
  one. Four states, never one: empty-and-correct, empty-and-complete (a
  **win**, e.g. a drained **Inbox**), empty-and-broken, and unreachable —
  which behind Tailscale (**LVTM-0005**) is routine, and must name Tailscale
  rather than blame the server

## Flagged ambiguities

- "Goal" was initially used loosely for both dated targets and open-ended
  ambitions — resolved: both are **Goals**, distinguished by **kind**
  (Dated vs Open-ended), because they share progress, category, and links
  and differ only in what forces the reckoning.
- "Streak freeze" and "pause" were conflated while grilling — resolved as
  two distinct concepts: a **Shield** forgives a miss, a **Pause** means
  nothing was due.
- "XP" was used as though it were a **score** — resolved: it is **growth
  measured from a baseline**, which is why every figure is windowed and no
  lifetime total exists. A score accumulates; growth is always *since*
  something.
- "Losing XP" covered two different things while grilling — resolved as
  **Lost** (a realized negative row, pricing accumulated state that was
  destroyed) and **Forgone** (a counterfactual, pricing activity that never
  happened). They are displayed side by side and neither double-counts the
  other; conflating them prices one failure twice.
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
  last and summing weigh-ins is nonsense. Resolved by
  [13](./updates/shipped/13-measured-goal-reading-log.md) as **two folds
  onto one number, not two kinds of Goal** (**LVTM-0011**): both produce a
  `current`, and a single formula reads progress off it. The distinction
  needed a name — **measure kind** — but not a second subsystem.

- **A Goal's `current_value` was a stored derived number, and nobody
  noticed** — because no example needed a *level* until a weight tracker,
  and a sum could be read as a running total. Resolved by
  [13](./updates/shipped/13-measured-goal-reading-log.md) D1: the column is
  **removed** in favour of an append-only **Reading** log. It was the last
  thing in the schema violating **LVTM-0006**, and the only column where
  writing a new fact *destroyed* the old one — a hard delete wearing an
  `UPDATE`, in a repo whose rule is that nothing is hard-deleted.

- **01 D3's progress formula was simply wrong for a level.**
  `current_value / target_value` reports a 197.5 lb weigh-in against a 180 lb
  target as **110% complete** while you are still 17.5 lbs away. Not an
  ambiguity but a live bug in a shipped decision, found by
  [13](./updates/shipped/13-measured-goal-reading-log.md) on the way in and
  fixed there by adding `start_value`:
  `(current − start_value) / (target_value − start_value)`, which also makes
  ascending and descending Goals one formula. The *ladder* D3 established is
  untouched.

- **`GoalProgress` named two different things.** 04 D11 used it for the
  bot's capture operation, and 05's widget kit for the component that renders
  a Goal — a collision that only became visible when
  [13](./updates/shipped/13-measured-goal-reading-log.md) D6 parked a second
  chart component (`MeasureChart`) beside the widget. Resolved by renaming
  **the operation** to `Reading`, which also restores the pattern in 04's
  list (`Item`, `Entry`, `Completion`, `Reading` — all entity names; the odd
  one out was odd only because the entity did not exist yet). The widget
  keeps its name; no mechanism changed.

- **"Area views vs time views" read as two kinds of object** — 02 listed
  them as a split in what a view *is*. Resolved as **one grammar with a
  different axis pinned**: an area view fixes `areas`, a time view lets each
  widget fix its own window. The **Daily** view is what forced it — it wants
  today's due Tasks *and* dateless **Open Loops** on one screen, which a
  single view-wide filter cannot express, since `window:today` and
  `due:none` cannot both hold.

- **"A view is a saved question" was true but mechanically empty.** 02 D6
  established it and nothing said what was actually *stored*. Resolved by
  **LVTM-0010**: a scope, and nothing else — no widget list, no order, no
  ids. The test that settles new proposals: if something wants to live on a
  view row, it almost always belongs on the entity row instead, which is
  where `pinned` went.

- **"Daily nudge" promised something the notifier will not deliver.** 01
  wrote the **Overdue** state as pinning to the dashboard *with a daily
  nudge*, at a point when the only push design on the table was TIQ-0003's
  two kinds. Resolved by **LVTM-0015**: it is a **Check-in** question
  competing for one of three stake-ranked slots, so it is often *not* daily,
  and deliberately fades as it ages. The dashboard pin — which is what
  actually guarantees visibility — is unchanged.

- **"Notification" was covering four different prices.** The word spanned a
  scheduled digest, an interrupt, a line inside a digest, and a figure you
  had to go and look at — which is how eighteen candidate pushes accumulated
  without anyone noticing the count. Resolved by naming the four surfaces
  separately (**Push**, **Receipt**, Check-in line, dashboard) and rationing
  only the scarce one. The test that settles new proposals: *does it need an
  answer from me?* If not, it is not a **Push**, however important it is.
