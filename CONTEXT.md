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
An Item with a concrete action you intend to complete. Completed by its id
(`done 7`), or by its **name** only when exactly one open Task could be
meant, and always on a confirming tap. A capture that matches an open
Task is still captured, never held back; you say it was the same Task with
one tap.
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
stays Active, pins to **Today**'s **Alert zone** (uncapped, slips-exhausted
first), and its countdown runs
negative. Nothing auto-closes — it waits to be answered with Achieved,
Extend, or Missed: in the **Check-in** (Achieved and Missed, each behind a ✅
that names the Goal, the figure and "can't be undone"; Extend there only points
to the web) or on the Goal's "Close this goal…" sheet (all three; Extend needs
a new date and a reason). The Check-in's question states the verdict the data
gives — a `level` Goal's weekly average of the last completed week by its due
date, a `sum` Goal's total — without preselecting an answer (ticket 163).

It is also a **Check-in** question, but *not* a guaranteed daily one — and
under **LVTM-0023** it is asked roughly **once**. It sits permanently in
**Stake**'s *exit* tier, so it is outranked whenever any **Backfill** or
**Review** exists, and its dedupe key is its **target date** — so it
reappears only if you **Extend**, which makes an extension the thing that
re-earns the question. An aging Overdue Goal therefore fades structurally,
with no decay rule (**LVTM-0015**). That follows **LVTM-0014** — 09 gave
overdue Goals no XP cost because the permanent **slip count**, the
3-extension cap and the **Alert zone** pin already punish them. Structure
punishes; the notifier does not. ⚠️ Safe only because the Alert zone is
**uncapped**: if that ever caps, this ordering must be revisited.

**Extend**:
Moving a Goal's target date. Always costs a written reason, increments the
permanent **slip count**, and records the previous date. Allowed three
times; after the third, only Achieved or Missed remain.
_Avoid_: reschedule, push back

**Checkpoint**:
A dated target that serves one bigger Goal, one level deep: the month's
**weight** or **strength** target on the way to a longer outcome, rendered
inside the Goal it serves (**LVTM-0019**, **LVTM-0038**). It carries no
Readings of its own: a weight Checkpoint is a target on its Goal's own
Reading log ("≤ 197.0 by Dec 31"), and a strength Checkpoint is met when no
exercise went a 2-week window without a **Gain** during its month, every lift
getting its first 2 weeks from the month's start. Its
verdict, **met** or **missed**, is a fold at its date: it never goes
**Overdue**, never asks, and cannot be extended; only the Goal it serves
does. A Checkpoint never has Checkpoints of its own.
_Avoid_: milestone, sub-goal, step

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
like an **Entry**, never hard-deleted. A `level` Goal does not read its
latest Reading: it reads the **Weekly average** of its Readings
(**LVTM-0041**).

Deliberately **not an Entry**, despite the identical shape: an Entry is
*period-scoped*, driving **Remaining** against a bound inside a day, week or
month, while a Reading is *goal-lifetime-scoped*, driving a percentage
toward a target date with no periods at all. The same split that kept
**Habit** and **Allowance** apart (**LVTM-0004**). One event that is
genuinely both — "$500 into savings" — is captured as two operations from
one message, never derived one from the other.
_Avoid_: measurement, datapoint, weigh-in (that is the **Habit**), progress
entry

**Weekly average**:
The mean of a `level` **Measured Goal**'s live **Readings** dated in one
Pacific Monday–Sunday calendar week. A `level` Goal's `current` is the
Weekly average of the latest *completed* week that has a Reading (else the
week so far, else `start_value`), and a due date's verdict is the Weekly
average of the latest completed week ending on or before it. Daily Readings
stay as logged; only what the Goal *reads* from them changes. **This week so
far** is shown beside the headline and never feeds a percentage, a verdict
or a pace (**LVTM-0041**).
_Avoid_: rolling average, 7-day average, moving average

**Habit**:
A recurring commitment tracked by consecutive completions, with its own
entity and its own completion log. Its **schedule** is either a set of
weekdays (daily = all seven) or a target number of times per week.

The schedule is a **Version**, not a column — it is read as-of-the-date, so
changing 3×/week to daily never re-judges last March (**LVTM-0024**).
⚠️ Switching *between* the two kinds is **refused**, not versioned: the two
count different periods, so a streak spanning both is not a number. Archive
and create a new Habit instead. The Habit row itself carries no `state`
column — see **Pause**.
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
the streak and the fold would stop being reproducible. ⚠️ Safe only because
**LVTM-0024 refuses** schedule-kind changes: a Habit can never acquire or
change an anchor, so this rule needs no versioning of its own. Were the kind
versionable, the anchor would have to move onto the version row and the grid
*would* slide underneath a live streak.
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
date. ⚠️ It is *domain truth* **and** the economy's only record of that
night — **LVTM-0026** deleted the separate XP copy that used to sit beside it,
because a frozen copy of a fact that can still move is exactly how the streak
and the XP window came to disagree.

**Streak**:
The number of consecutive `met` **periods**. Always derived from the
underlying log — Completions for a Habit, Entries for an Allowance — never
stored as a mutable counter. A period breaks a streak only once that period
has *closed*: today's undone daily habit, and today's not-yet-blown calorie
Cap, both break nothing until midnight. A break resets the streak to zero;
there is no automatic forgiveness. Also the input to **Consistency**, which
prices a Habit's or Allowance's completions higher the longer its streak
([LVTM-0030](./docs/adr/0030-consistency-re-prices-the-unit.md)).

**Best**:
The longest run of met periods a Habit or Allowance has in its log **as it
stands now**: a fold, read fresh, like every other number
([LVTM-0040](./docs/adr/0040-every-record-is-the-truth-of-the-log.md),
superseding **LVTM-0027**'s stored peak). An open period counts as the log
says it stands right now, so logging over a Cap this evening takes back what
this morning showed. Whatever changes the log moves it whichever way the truth
goes — a **Backfill**, a **Correction**, a void. ⚠️ Honest late logging can
therefore cost a record; the user accepted that (*"Truth everywhere"*), and
the answer to logging smaller to protect one is that the record is only ever
the log. The old `best_streak` columns stay in the schema, unread and unwritten.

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

An **append-only interval** — a dated row with a start and an optional end,
voidable like an **Entry**, never a column (**LVTM-0024**). A
`paused_from`/`paused_until` column pair would let a second holiday erase the
first, and a plain `state` flag re-reads *today's* pause against *all* past
periods, greying the whole heatmap backwards. An open-ended row is paused
indefinitely.

⚠️ **A partially-paused period closes `met` if it was met, else `paused`.**
A Pause means nothing was ever expected, so it must never cost a period you
had already earned.
_Avoid_: deactivate (that is **Archive**), stop, disable

**Frozen day**:
A whole day declared off. It excuses every **Period** that *is* that day,
and a longer Period only when every one of its days is frozen: one frozen
Thursday leaves a 3-per-week Habit's week, and a monthly Allowance's month,
still owed. To let one weekly or monthly commitment off, **Pause** it on
its own. A frozen day removes the obligation, never the reward: anything
logged on it still counts. Tasks are never covered.
_Avoid_: rest day (that is the standing weekly rule), Shield

**Allowance**:
A quantity tracked against a bound, per period — "how much am I still
allowed today". Its own entity, quantity-valued, with its own **Entry** log,
a **unit**, and a **direction** (**Cap** or **Floor**). Deliberately *not* a
Habit: a Habit is binary and known done the moment you log it, whereas an
Allowance carries a magnitude and stays indeterminate until its period
closes, because the next Entry can still blow it.

Its bound is a **Version**, read as-of-the-date, so tightening a Cap never
re-judges a closed period (**LVTM-0024**). ⚠️ Its **direction** and its
**period** are **not editable at all** — Cap↔Floor and day↔month change what
a period *is*, so there is no continuity to version; archive and create a new
Allowance. It has no `active` flag: ending one sets **`archived_from`**, a
date, so it stops being due from that day and stays due before it.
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
soft-deleted Items, Goals, Habits and Allowances. ⚠️ There is nothing to
exempt any more: **LVTM-0026** deleted the `ledger` table, so voiding an Entry
re-folds the XP that Entry earned, exactly as it re-folds `Remaining`.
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

### Training

**Exercise**:
Reference data naming one movement — its primary and secondary muscles, its
equipment class, its cues and its demo images. Consulted when a Card slot is
filled and when form is shown, never dereferenced by a fold. Seeded from
`free-exercise-db` (public domain, 876 rows) by a deterministic script, exactly
as `food` is.

Every Exercise has a stored **kind**, `strength` or `cardio` — stored, not
derived, because nothing in the data marks a row you added. Strength is the
curated dataset only. Cardio is the dataset's 14 cardio rows **plus any you
add** (a name and an equipment class — "Outdoor run", "Swim"), since the
dataset lacks the commonest. A cardio Exercise's muscles are never read:
the dataset tags all 14 `quadriceps`, rowing included.
_Avoid_: movement, lift, workout (for a single exercise)

**Program**:
The whole of what you are currently training — a ring of **Cards**, plus the
band each muscle group is being held to. Freely mutable, because nothing
historical reads it (LVTM-0032).
_Avoid_: plan, routine, split, mesocycle

**Card**:
One workout's worth of **Slots** — "Full Body A". A position in the Program's
ring, *not* a weekday: the next Card is decided by how many Sessions you have
finished, never by the date.
_Avoid_: day, workout day, template day

**Slot**:
One line on a Card: an Exercise, a target set count, a rep range and a load.
The unit the progression fold rewrites.
_Avoid_: exercise entry, row

**Session**:
One visit to the gym, holding its own frozen copy of a Card's prescription and
the **Sets** you actually logged against it. The frozen copy is what makes a
Session historical rather than a view onto a template.
_Avoid_: workout, training day (as the stored thing)

**Set**:
One logged effort: reps at a load, against a Slot of an open Session. Load is a
scaled integer under LVTM-0007 — 22.5 lb is `225`.
_Avoid_: rep, lift, attempt

**Bout**:
One logged piece of cardio against a cardio Slot — a **duration** (required),
a **distance** (optional: a Stairmaster or a rope has none), the **Zone**
it was mostly done in, and optionally an average heart rate. A cardio Slot
prescribes a duration range and a Zone, never sets × reps × load. Intervals
are one Bout logged at the Zone of their hard efforts, their structure
written in the Slot's notes, not modelled. Typed in from the watch; an Apple
Health import is a later ticket.

A cardio Slot progresses by **double progression on duration**, folded from
its Bouts as **LVTM-0033** folds loads: a Bout that reached the top of the
range **at or below** the prescribed Zone opens the next Session's range one
**increment** higher (default +5 min, overridable per Slot); a Bout above
the Zone holds. An interval Slot's increment is 0 — it holds until re-shaped.

A Bout may also stand **alone**, with no Session — a Saturday run, a hike.
It counts toward cardio **Coverage** and is judged for **Gains**, but has no
Slot, so no prescription and no progression, and it never moves the ring. It
**never completes the gym Habit**: a ten-minute walk must not keep a gym
streak alive; a cardio streak is its own Habit.
Not a
**Set**: a run is not "1 set of 1,800 seconds", and no strength fold reads a
Bout.
_Avoid_: set (for cardio), workout, session (that is the whole visit), cardio set

**Zone**:
A heart-rate zone, 1–5, **as your watch reports it** — a self-report off the
watch, trusted the way **RIR** is. Life View never computes one from a heart
rate: the watch derives zones from a resting heart rate it keeps updating,
and a second derivation here would disagree with it about what Zone 2 was.
_Avoid_: intensity (unqualified), effort (that is **RIR**'s word), HR zone

**RIR**:
Reps in Reserve — how many more you could have done, recorded once per Exercise
on its last set, as `0` / `1-2` / `3+`. The term the progression fold reads to
size a jump.
_Avoid_: RPE, effort, intensity

**Completeness**:
Logged Sets ÷ prescribed Sets for a Session, capped at 1. A cardio Slot is
**one unit**, earned as `min(1, minutes ÷ the range's bottom)` — a 10-minute
ride on a 20–30 Slot earns ½, and minutes past the bottom earn nothing more. Not a stored number
and not a score — a **multiplier on the Gym Habit's price** (LVTM-0034). It is
`1` wherever there is no prescription and `0` for a gym day whose Session was
never opened.
_Avoid_: session score, adherence, compliance

**Coverage**:
Weekly Sets per muscle group, folded from the Set log, shown against that
muscle's **band**. Secondary muscles count 0.5 by declaration, never by
measurement. It audits your Program; it never writes one (LVTM-0035).
Cardio is **one more row**: weekly **minutes** folded from the Bout log, Zones
4–5 counting **double** (vigorous) and Zones 1–3 once, against a seeded,
editable band of **150–300** with its source (the WHO adult guideline) printed
beside it. No per-Zone bands — nobody publishes a defensible split.
_Avoid_: balance score, volume score

**Block**:
The stretch of training between two coach reviews — conventionally 4–6 weeks,
ended deliberately rather than on a timer. The only cadence at which an LLM is
allowed to touch the Program.
_Avoid_: mesocycle, cycle, phase, period (period means something else here)

**Gain**:
An exercise beating its **bar**, the best set of the last 3 weeks, with a set
that is **at least as heavy**, has **3+ reps**, and is **estimated stronger**
(estimated 1-rep max). So the heavier the jump, the more reps you may lose:
against 100 × 10, 105 × 9, 110 × 7 and 120 × 4 are Gains and 105 × 8 is not.
A lighter set never counts. Bodyweight moves compare reps and holds compare
seconds, with no estimate. A cardio **Bout** is a Gain over its bar (the best
Bout on that Exercise in 3 weeks) if it was **at or below the bar's Zone**, **at
least as long**, and either **longer** or — both carrying a distance —
**farther**: the Zone plays the weight, pace plays the estimate. A harder
Zone or a shorter Bout never counts. Judged per exercise across Sessions and Cards,
from the logged sets alone. The bar is always a real set you can name; a bad
day cannot lower it, and a peak older than 3 weeks (say, from before a
break) expires. Deliberately not a moving average: that needs an estimate
to average and counts one step up as several Gains. The estimate only judges
a Gain; it never decides the next prescription (**LVTM-0033**). The user's standard of
progressive overload is *a Gain on every exercise every 2 weeks*; a month's
strength **Checkpoint** is met when no exercise went a 2-week window without
one. That standard and the Checkpoint read **strength** exercises only.
_Avoid_: PR, improvement, progress (progress is the Goal bar)

**Stall**:
A Slot whose last two finished Sessions each brought **no Gain**. Counted in
Sessions, never in weeks, so a missed gym week cannot fake a Stall. More reps
at the same weight is a Gain, so it is not a Stall (decided 2026-11-14,
replacing "load held twice"). Reported for strength and cardio Slots alike; a deload
candidate once more than one **strength** Slot is stalled at once (a deload
lowers a load, and a cardio Slot has none). Costs no XP — structure
punishes, the economy rewards (LVTM-0014).
_Avoid_: plateau, failure, regression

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
count on **Today**'s inbox row, is what keeps it a queue that drains
instead of
the junk drawer Task_IQ's `Other` became.
_Avoid_: other, uncategorized, misc

**View**:
A saved question over stored data — *not* a stored value. Nothing is ever
tagged with a view's name. Mechanically a view is a **scope** plus the
**widgets** that read it, and it stores *nothing else* — no widget list, no
widget order, no ids (**LVTM-0010**).

Two kinds by what they ask, which turned out to be **one grammar with a
different axis pinned**: an **area view** fixes `areas` and lets each widget
choose its time; a **time view** (**Today**, **Growth view**) leaves `areas`
open
and lets each widget fix its own time. There is **one** layout, not two:
every Area renders through the same component, so `Fitness` and Area #7 are
the same page pointed at different scopes (**LVTM-0017**). Only user-built
views are rows in a table; an area view is a route derived from its **Area**.

An **area view** is a **review** surface — the live "how much am I still
allowed today" gauge belongs to **Today** and the bot, which answer it
faster.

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
rows to show. Nine exist: `FilteredList`, `RemainingGauge`, `StreakPanel`
(one component for Habits *and* Allowances, since both streak over **period
outcomes**), `GoalProgress`, `MeasureChart`, `Heatmap`, `ProgressionBadge`,
`QueueCount` and `AreaShare` (this Area's windowed XP share plus the
computed top-earning rival; renders only where the scope is exactly one
Area).
A widget never multiplies for a time horizon: the same Allowance is a
`RemainingGauge` at `window=today` and a `StreakPanel` at `window=30d`
(**LVTM-0018**).
Logging an **Entry** is a sheet raised from a gauge, not a widget of its own,
because backdating and correction need a form — and where there is no gauge,
from the **today cell** of the streak, the one square whose outcome is still
undecided.
_Avoid_: card, tile, module, block

**Today**:
The home screen and one of two cross-Area surfaces — where you **act**
(**LVTM-0020**). Fixed at `window=today`, so it has no range control; a range
picker on it would make it **Growth view**. Order is fixed and never
reorders: **gauges → habits → due today → open loops → inbox row**. Gauges
take the fold because 07's **Check-in** already pushes the morning through
chat, while a live gauge is the one thing chat cannot hold. It **truncates
nothing** (**LVTM-0021**).
_Avoid_: dashboard, home, daily view

**Growth view**:
The other cross-Area surface — where you **review** (**LVTM-0020**). Named
for the **Growth** figure it leads with: a merged panel whose windowed XP
total *is* the per-Area breakdown's header, then **Lost**/**Forgone**, the
**Heatmap**, the **Level** marker, and the **Coaching note** archive. Sits at
the same altitude as an Area page, which **LVTM-0017** also made a review
surface.
_Avoid_: dashboard, stats, profile

**Alert zone**:
A strip above **Today**'s fixed body, **absent on a good day**, holding
anything that passes one rule: *a persistent, decaying condition that nothing
will re-announce* (**LVTM-0021**). Two things qualify — **Unclassified** ≥ 1,
and **Overdue** Goals, ordered slips-exhausted-first then longest-overdue.
Uncapped. A **Breach** is excluded because its own **Receipt** already
announced it and it does not decay; `Unsorted` is excluded because nothing
about it decays.
_Avoid_: banner, alerts, notifications (which are **Push**es)

**Mark**:
One day's cell on the **Heatmap**: `satisfied ÷ required`, where *required*
is every scheduled **Period** closing that day plus any dated **Task** due
(**LVTM-0022**). Six states — nothing due, required-and-none-met, partial,
all satisfied, **shielded**, **paused**. ⚠️ *Nothing due* and *none met* are
**different marks**; conflating them makes a rest day read as a failure. A
dateless Task completion earns no mark, exactly as it earns no XP. A
**Breach** gets no state of its own — the overshoot appears on tap.
_Avoid_: square, contribution, dot, streak cell

**Pinned**:
A flag on an **Allowance**, **Habit**, **Goal** or **Area** row saying it
sorts first. Deliberately on the entity, never on a view — so one toggle
holds everywhere that entity appears, and so nothing about ordering has to
be stored per view. Unpinned things follow a computed urgency order
(breached first, then nearest to bound).
_Avoid_: favourite, starred, featured, priority

**Inbox**:
The single screen for everything **awaiting your answer** — the
**Unclassified** and **Unsorted** capture queues, drained Unclassified
first, *and* the Check-in questions that lost the cap-of-three cut: an
un-repaired **Backfill**, an **Overdue** Goal, a due **Review**
(**LVTM-0023**), a **Re-shape**. It is where the Check-in's `+N more →` lands, and the only
home an un-repaired period has — **Today** is fixed at `window=today`
(**LVTM-0018**), so last night's closed period cannot render there.

Deliberately **not a view**: it has no **scope**, which is what stops
`Unsorted` from becoming selectable as an Area anywhere in the UI — that
holds unchanged under the widening, and `/inbox` still gets no bottom-bar
slot. Empty is its success state, and reads as such.
_Avoid_: triage queue, pending, review (as the screen name)

**Sweep**:
The optional bulk re-tag offered when you add an **Area** — the one
operation that overwrites correctly-classified data on a machine's
suggestion. Previewed grouped by the Area things would move *from*,
applied under a single batch id so it undoes as a unit.
⚠️ **Selected per item, not per group.** Candidate matching is a plain
label substring against the destination Area (deliberately not a third
LLM call site), which is genuinely noisy — sweeping into "Work" proposes
"Finish homework" and "Workout at the gym" alongside real matches. A
group-level opt-out made that noise a one-tap bulk mis-file; selection
starts empty and is opted **in**, one item at a time (a group header can
still tick every item under it at once, but that's a convenience for a
group you've actually read, never the default).
⚠️ It **does** rewrite history: since **LVTM-0026** the Area is inherited
live, so a sweep re-attributes the historical XP of everything it moves and
`AreaShare` shifts on every affected page. ⚠️ The preview's XP figures are
**windowed** (30 days, carrying a `since` date), never a lifetime total —
[LVTM-0012](./docs/adr/0012-xp-is-windowed-growth-from-a-baseline.md)
forbids an unbounded total even in a one-shot preview, so the figure
understates a years-old item's true re-attribution rather than breaking
that rule. The batch id — not the old Ledger immutability — is the safety.
_Avoid_: bulk edit, reclassify, migration

**Progression**:
The global XP economy — one economy for the whole system, never one per
Area and never one per Goal. **Folded from the domain logs** — Completions,
Entries, and the two completion dates — at as-of-the-date rates
([LVTM-0026](./docs/adr/0026-the-economy-is-a-fold-not-a-ledger.md)), and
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
baseline is the first row in the logs. Broken down **per Area**, which is the
load-bearing read: "your `Career` Area earned 4% of your growth this
month" is the fact the aggregate cannot state. ⚠️ Distinct from **Growth
view**, the screen, which is named after this figure because it leads with
it.
_Avoid_: total, score, lifetime XP

**Level**:
The curve of all-time XP — `Best`, for XP. Folded from **positive** deltas
only, all time, read fresh from the log as it stands now
([LVTM-0040](./docs/adr/0040-every-record-is-the-truth-of-the-log.md),
superseding **LVTM-0027**'s stored `xp_high_water`). It **never falls from a
loss** — a missed gym day, a Breach or a lost streak adds nothing negative, no
demotion, no decay — and falls only when the log changes to say an earn never
happened (a void, a Correction, a late Entry that breaches a Cap). The only
unwindowed figure in the system, and deliberately coarse: it moves a handful of times
a year so that each move is an event. The curve is quadratic over 100
levels (`A·n²`), expressing **progressive overload** — doing the same
amount next year as last visibly slows your leveling, because that is a
plateau. There are **no per-Area levels**.
_Avoid_: rank, tier, prestige

**Forgone**:
What consistency would have been worth — the XP of periods that were
**due and not met**, priced at the rate and weight in force *at that time*.
A counterfactual, definable only where a schedule said something was due.
⚠️ Since **LVTM-0026** it is priced by the *same* lookup as a realized earn,
so the two are one code path branching on `met`. Distinct from a **loss**: a loss prices the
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

**Consistency**:
The factor a **Streak** applies to the price of its own completions —
`(101/100)^s`, where `s` is the streak **entered**, capped at **×2** (reached
at 70). The second factor on an award beside **Weight**, and deliberately a
different axis: Weight is what a commitment costs you, Consistency is what
having kept it up has earned. Applied inside the one pricer, so a **Forgone**
unit is re-priced by exactly the factor its realized twin would have been —
day 41 costs ×1.49 to forgo *because* it pays ×1.49 to meet
([LVTM-0030](./docs/adr/0030-consistency-re-prices-the-unit.md)). ⚠️ Reads the
streak *coming into* the period, never the streak reached, which is zero on a
failed period and would break that mirror. A fixed constant, **never
versioned** — a streak spanning two curves is not a number. Exists only where
a Streak exists: a **Goal** or **Task** prices at ×1.0 forever, because
neither is returned to.
_Avoid_: multiplier, combo, streak bonus, momentum

**Version**:
One dated row of a commitment's configuration — a bound, a schedule, a due
date — carrying an `effective_from` and **read as-of-the-date, never
as-of-now**. The general form of what **Weight** and `xp_rates` already do,
widened by **LVTM-0024** from *what prices the counterfactual* to
**anything `mark(day) = satisfied ÷ required` reads**. The test excludes
`area`, `name` and a **Measured Goal**'s `target_value`, none of which the
fold reads.

Lives on a typed side-table, never on the entity row. The invariant: *if the
fold reads it, it is not a column on the entity* — the entity keeps identity
and cosmetics.
_Avoid_: revision, snapshot, history row, audit row

**Supersede**:
Appending a new **Version** — the ordinary edit, and the default. Lands at
**`effective_from` = the next boundary of the smallest unit the field divides
into**: the next *day* for a divisible quantity, the next *period* for an
indivisible count. Never today, so tightening a Cap at 3pm cannot fire a
**Breach** for what you consumed under the old bound.

A multi-day period is then judged against the **day-weighted blend** of the
versions spanning it — `2400×(14/30) + 2100×(16/30)` — so ⚠️ **a period never
holds two configurations and never yields two verdicts.**
_Avoid_: update, change, retune (that is the intent, not the operation)

**Correction**:
Editing a **Version** in place, asserting the value recorded was **never
true**. The second and last act that can move a closed verdict
(**LVTM-0025**), and the opposite claim to a **Backfill**: *different*, not
*incomplete*. History re-folds and **Best** follows the log (**LVTM-0040**: a **Backfill** moves it the same way, whichever direction the truth goes).

⚠️ Because it is indistinguishable from a **Supersede** at the point of use,
the UI must keep them separate — superseding is the default, correcting is a
quieter action on the version-history strip. The app must **never infer**
which was meant; a threshold deciding that 2400→240 "looks like a typo" is a
tuned number making an irreversible choice about your history.
_Avoid_: fix, amend, edit (unqualified), void (that is for **Entries**)

**Archive**:
Ending a commitment from a date — `archived_from` — rather than flagging it
inactive. It stops being due from that day and **stays due before it**. Also
the escape hatch for every refused edit: changing a **Cap** to a **Floor**, a
daily period to a monthly one, or a Habit's schedule kind is done by
archiving and creating anew, because those change what a period *is*.
_Avoid_: deactivate, disable, close, delete (that is soft-delete)

**Coaching note**:
A short LLM-written commentary on a closed period, generated once at close
and **stored** — since **LVTM-0026** deleted the `ledger` table, the *only*
thing in this system written down because it cannot be re-derived. ⚠️ A
**Correction** or **Backfill** touching its period therefore leaves it quoting
numbers that have since moved, so the repair write queues a regeneration on the
bot's async loop (the receipt still lands immediately) and the new note
**appends** for the same period — latest by `created_at` is current, the note
you actually read stays readable. That is a *supersede*, not a Correction: it
was honest when written and the month underneath it moved. Its figures are *generated, not folded*, so it is rendered as
commentary beside the authoritative numbers, never as the number itself.
_Avoid_: summary, insight, recommendation

**Ledger**: ⚠️ **retired 2026-08-30 — there is no Ledger.**
[LVTM-0026](./docs/adr/0026-the-economy-is-a-fold-not-a-ledger.md) deleted the
table. XP is **folded from the domain logs on every read**, at rates and
weights looked up as of each period's own date, and read the same four ways it
always was — **Level** (`Σ Δ>0`, all time), **Growth** (`Σ Δ` in window),
**Lost** (`Σ Δ<0` in window) and **Forgone** (the counterfactual). Retuning
still never moves your history, because `effective_from` does that job rather
than a baked delta. There is no separate *economy truth*: the completion log
**is** the economy, which is why the streak and the XP window can no longer
disagree about the same night.
_Avoid_: ledger, XP log, transaction, booked row

### Capture surface

**Operation**:
One write the classifier proposes from a single message. A message yields a
*list* of them, freely mixed — "gym done, $12 on lunch, call the dentist
friday" is a **Completion**, an **Entry** and an **Item** at once. The five
kinds are `Item`, `Entry`, `Completion`, `Reading`, an action on an
existing row, and — since **LVTM-0029** — a `create` bringing a new
commitment into being. Capture-shaped operations land immediately;
operations naming an existing id wait for a confirming tap, and a
`create` **always** does, on a prompt that names every permanent field
(**LVTM-0009** as amended by **LVTM-0029**).
_Avoid_: command, intent, action (for the whole set — `action` means
specifically the id-naming kind)

**Change set**:
A list of configuration **Operations** — create, **Supersede**, **Archive**
— proposed together to re-shape your commitments around what you now want,
and written **only** when you approve it. Approval is of the whole set, with
any single line deselectable first; nothing in it lands on the model's
say-so (**LVTM-0029**, widened from one creation to a set). The agent that
drafts one can only store it pending; only a Life View screen applies it
(**LVTM-0042**). Each line names
its permanent fields in full, as a lone `create` prompt does, and a
**reason** that quotes either a folded number from your own log or something
you said in the conversation that produced it, or a **Standing fact** — never outside knowledge
presented as fact (that may only be asked as a question). A line that ends a
**Streak** (a refused edit done as archive-and-recreate) says so.
**Correction** and **Backfill** lines sit apart, under *rewrites history*:
they move closed periods, and everything else only moves the future. Such a
line's reason is always your own statement; the agent may *spot* a suspect
record in the log, but it asks about it, and the line is drafted only once
you answer — a suspect value cannot tell a typo from a change of mind, so the
log alone never justifies one.
A Change set may re-structure a **Program** — its **Cards**, **Slots**,
exercises, set counts and rep ranges, or a whole new Program — but **never a
load**: the weight and reps you open at stay the **LVTM-0033** fold, and a new
exercise starts in calibration as it always has. The agent may read every
Session and comment on loads; a comment is prose, not a line. A new Program is built by **interview**,
not by general knowledge: the agent may *offer* exercises as a question
("Romanian Deadlift or Good Mornings?"), and the line's reason is your
choice.
Lines may also re-file or merge **Areas**, re-price `xp_rates` and change
push settings. Every line carries an **impact**: the app dry-runs it
through the real folds and prints what moves — a **Streak** ended, a **Best**
moved, history re-filed, XP re-priced across *every* commitment the rate
touches, a Program's **Coverage**. The impact is computed, never written by
the model; if any line's dry run fails, the whole set is refused back to the
agent and never reaches you.
Only **one** Change set is pending at a time; drafting another supersedes it.
Every dry run is **re-run at approval**: a failure refuses the set, and a
changed impact re-renders the screen with the change marked and asks again —
you approve impacts as they are now, never as they were when drafted.
The final approval is a ✅ tap in Telegram, never a web button: you review
and deselect on the web screen, but approval has **no HTTP route**, so
nothing on the tailnet — no agent with a shell — can approve for you
(**LVTM-0042**).
An applied set is never rolled back: backing out is a **new** Change set of
the inverse lines, with its own impacts and its own ✅ — an archived Habit
returns as a new Habit with a fresh **Streak**, never un-archived in place,
because the weeks lived under the set really happened.
_Avoid_: plan (a **Card** is the plan), proposal, batch, diff

**Standing fact**:
Something true about you that the goal-shaping agent should carry between
conversations — a preference, a constraint, an injury, a budget ("prefers the
bike to running"). Kept with the date you said it and the quote it came from,
and cited that way in any later reason, so its age is always visible. Only a
**Change set** line adds or retires one: the model's reading of a passing
remark never becomes a fact about you without your ✅.
_Avoid_: preference, memory, profile, note (that is a captured **Note**)

**Re-shape**:
The question a Goal's lifecycle event queues — a Goal created, achieved,
missed or extended anywhere other than the agent's own conversation —
asking whether to draft a **Change set** for what served it. Fired by
code on the event, never timed by the model (TIQ-0003); it reaches you only
as a **Check-in** question ranked by **Stake** or an **Inbox** item, never
as a push of its own (**LVTM-0015**: the push kinds do not grow).
It carries no draft: the agent runs in your own chat client, which the app
cannot open, so the question tells you to go ask and the drafting starts
there.
_Avoid_: suggestion, nudge, rebalance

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
are surfaced on **Today**'s inbox row, and both are queues that must
**drain**.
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
only one this project rations. There are exactly **four** kinds, and that
number does not grow with the system: **Check-in**, **Last Call**,
**Reminder** (**LVTM-0015**), and the **Countdown** (**LVTM-0037**, the one
deliberate exception to "a fact is never pushed"). Everything else reaches you by **Receipt**, a
**Check-in line**, **Today** or the **Growth view**.

The test for the scarce tier is one question: *does this need an answer from
me?* Deliberately **not** importance — a level-up is important and needs
nothing back. Importance decides what is worth showing; only answerability
decides what is worth interrupting for.
_Avoid_: notification, alert, ping (for the whole set — these blur the four
surfaces back together)

**Stake**:
What ranks a push's questions. **A tier, not a magnitude** (**LVTM-0023**):
questions sort by what the answer *does* — **repair › prevent › exit** — and
a magnitude only breaks ties *inside* a tier.

```
repair   a Backfill      the record is wrong right now
prevent  a Review due    a state change arrives at a known boundary
exit     an Overdue Goal nothing is getting worse
```

Never *how bad the thing is*, and ⚠️ **never forgone XP**, which misprices
all three: an **Overdue** Goal scores zero (**LVTM-0014** gives it no cost),
a **Review** has no economic event at all, and a **Backfill**'s XP is already
spent.
Inside a tier the magnitude is LVTM-0014's **loss** —
`SHARE × Σ xp_delta` over the streak — so a **Shield** legitimately drops
stake to zero. ⚠️ Its stated immunity to versioning is **void** — with no
booked rows it reads `xp_rates` like every other economy figure
(**LVTM-0026**). The answer is unchanged, since as-of-the-date lookup returns
what the row held; the immunity is simply no longer a reason to prefer this
formula.
_Avoid_: priority, urgency, severity, score

**Backfill**:
Answering for a **Period** that has already closed — *"went to the gym
yesterday"*. Needs no mechanism: because **LVTM-0006** stores nothing
derived, a late **Completion** or **Entry** simply changes what the next fold
returns, so the streak is genuinely restored — and since **LVTM-0026** the XP
is restored with it, because both read the same log. The highest-**Stake**
question there is, and the only one that can undo a loss already taken.
⚠️ It runs in reverse too: a **Cap** backfill revokes a fake `met`, dropping
the earn *and* booking the break loss. That is not a tax on late logging — it
costs exactly what logging on the day would have cost. Nor does a **Best** or
the **Level** hold anything back: both are folds of the log (**LVTM-0040**), so
a backfill moves them whichever way the truth goes.

Two shapes, opposite in sign and identical in rank: an unlogged **Habit**
period **rescues a real loss**, while an unlogged **Cap** period —
which closes `met`, since nothing consumed is trivially under bound —
**revokes a fake win**. ⚠️ Backdating restores the streak but *not* the XP;
that gap is [16](./updates/shipped/16-backdating-cannot-restore-xp.md).

One of the **two** acts that can move a closed verdict, and the one that
claims the past was **incomplete** rather than different (**LVTM-0025**).
Since **LVTM-0040** it no longer differs from a **Correction** in what it does
to **Best**: both re-fold it.
_Avoid_: catch-up, retro log, correction (that is a different act — see
**Correction**)

**Check-in**:
The morning push, sent in a **window** of 08:00–11:00 and only when it has
content. Carries at most **three** answerable questions — ranked by **Stake**
— a `+N more →` link to `/inbox` for the rest, fact lines (a spent
**Shield**, a broken streak, a **Pace** projection, the two queue counts),
and a **Motivation** quote. On the 1st the quote is replaced by the monthly
**coaching note**, in full.

Exactly four things are questions: a **Backfill**, an **Overdue** Goal, a
due **Review**, and a **Re-shape**. Everything else is a fact line, a **Receipt**, or belongs
to the **Last Call** — a question about the *present* is noise at 08:00.
⚠️ Delivered as **paired bubbles**, not one message: a silent context bubble,
then each question in its own bubble with its own unambiguous keyboard
directly beneath it, then a silent trailer holding the fact lines and quote.
Only the first bubble buzzes, so it is still one interruption
(**[20](./updates/shipped/20-telegram-message-shapes.md)**) — Telegram
inline keyboards attach below a whole message, so a shared keyboard across
questions would force every fact line and the quote above the buttons.
_Avoid_: digest, summary, daily — its predecessor was a *Digest*, which was
informational; this is a form you fill in

**Last Call**:
The evening push, in a window of 21:00–23:00, sent **only** when something
will close un-met tonight — an un-logged **Habit** period, an unreached
**Floor**. Carries at most **three** at-risk questions and a **Motivation**
clip. It needs no ranking of its own: every candidate is in **Stake**'s
*prevent* tier by construction, so the tier term is constant and only
magnitude bites (**LVTM-0023**). It exists
because a question about the *present* has exactly one useful hour: asked at
08:00 it is noise, since the day has not happened yet. Same **paired-bubble**
delivery as the **Check-in**; the clip rides the trailing silent bubble where
the quote would sit (**[20](./updates/shipped/20-telegram-message-shapes.md)**).
_Avoid_: evening digest, nightly reminder

**Reminder**:
The only push permitted to break the two scheduled windows, because it is
the only event neither caused by a write nor knowable at a fixed hour. Fires
**30 minutes** before a Task that has a date *and* a time, overridable per
Task in the web UI (**LVTM-0009**), carrying `[Done]` and `[Snooze]`. A
dated Task with no time gets nothing — the Check-in's day-ahead line already
covers it. ⚠️ Load-bearing since 03 D9 dropped Calendar: it no longer
*shares* the job of surfacing a timed Task, it is the only thing doing it.

**Countdown**:
The 06:00–07:00 push, sent alone every morning for the soonest-due **Dated
Goal** you switched on "Count down every morning", leading with its current
**Checkpoint**: days left (big), weight to go and pace, gym sessions left this
week, **Gains** due, and an eating line. A fact, pushed on purpose
(**LVTM-0037**). It escalates by colour, never by volume: 🟢 on pace, 🟠 at
risk, 🔴 only for a real miss. With no Goal switched on, it does not exist.
_Avoid_: daily reminder, nag, alarm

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
  all. Its `current` is a fold — the **Weekly average** of the latest
  completed week for a `level` (**LVTM-0041**, amending LVTM-0011's "latest
  live Reading"), `start_value + Σ` for a `sum` — and progress is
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
- **Nothing is written when XP is earned.** Every XP figure is folded from
  the domain logs on read, at as-of-the-date rates (**LVTM-0026**), so the
  streak, the heatmap and the XP window are three renderings of one fold and
  cannot disagree. No economy number is stored: the Level and every **Best**
  are folds too (**LVTM-0040**, superseding **LVTM-0027**'s high-water marks)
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
  **Area**, required. **Completions**, **Entries** and every XP figure carry
  none of their own — they inherit from their parent, **live**, with no
  historical copy anywhere (**LVTM-0026**, superseding 02 D10). Re-filing an
  Area therefore re-files its XP history, which is what filing means
- An **area view** shows what is tagged with that Area, *plus* what is
  linked to a **Goal** tagged with that Area — rendered **inside that Goal's
  block**, badged with its home Area (**LVTM-0019**). This is how one thing
  reaches two Areas without a second tag: the Area says what kind of work it
  is, the Goal link says what outcome it serves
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
  configuration — and it is the *same* page the six seeded Areas get, since
  none of them earns a hand-written one (**LVTM-0017**)
- A **Goal** absorbs what serves it: its chart, its linked **Habits** and
  **Allowances**, and contributing items all render inside its block and
  nowhere else, so the standalone streaks section holds only what serves no
  Goal (**LVTM-0019**)
- Retiring or merging an **Area** re-points every saved view referencing it,
  in the same transaction that re-tags the rows — so a saved view cannot be
  left pointing at something dead
- Every list response says **why** it is empty, because `[]` alone cannot
  distinguish an Area with nothing in it from a view asking about a retired
  one. Four states, never one: empty-and-correct, empty-and-complete (a
  **win**, e.g. a drained **Inbox**), empty-and-broken, and unreachable —
  which behind Tailscale (**LVTM-0005**) is routine, and must name Tailscale
  rather than blame the server. ⚠️ Drawn at last in
  **[21](./updates/shipped/21-empty-states-and-app-shell.md)**:
  empty-and-broken is a genuine fetch failure and gets its own `--bad`-tinted
  zone, extending **LVTM-0028**'s reservation of `--bad` beyond a domain
  breach to any real technical failure; unreachable stays deliberately
  calmer — a neutral zone, never `--bad` — since it names its own one-toggle
  fix rather than describing an error. The offline service-worker cache
  covers `Today` and the app shell chrome only; `Growth` and all six Area
  pages stay dark without Tailscale, since 07's Check-in already carries the
  day ahead, at-risk streaks and the coaching note into chat.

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
  and deliberately fades as it ages. The pin — now **Today**'s **Alert
  zone**, and what actually guarantees visibility — was strengthened to match
  by **LVTM-0021**: uncapped, so an aging Overdue Goal that has left the push
  entirely still occupies the home screen until it is resolved, extended or
  abandoned.

- **"Anything linked appears there and nowhere else" was written globally
  and meant locally.** **LVTM-0019** made a **Goal** absorb its **Habit**s
  and **Allowance**s to stop one subject rendering as three widgets on one
  page. Read as a global visibility rule it emptied **Today**: the gym Habit
  and the calorie **Cap** are both linked to a weight Goal, so the checklist
  and the gauge would both vanish — making *linking* a punishment. Resolved
  by scoping it in the ADR: it is a **per-surface composition rule**, so a
  surface rendering no Goal block has nothing to absorb into.

- **"Notification" was covering four different prices.** The word spanned a
  scheduled digest, an interrupt, a line inside a digest, and a figure you
  had to go and look at — which is how eighteen candidate pushes accumulated
  without anyone noticing the count. Resolved by naming the four surfaces
  separately (**Push**, **Receipt**, Check-in line, **Today**/**Growth
  view**) and rationing only the scarce one. The test that settles new
  proposals: *does it need an answer from me?* If not, it is not a **Push**, however important it is.

- **"Versioned" was scoped to *pricing*, and that hid three fields.** 09 D7
  wrote the rule as *anything that **prices** the counterfactual is versioned*
  and applied it to `weight` and `xp_rates` — correctly, but the wording
  quietly excluded fields that do not price anything because they decide
  whether a period was **due at all**. `Habit.state`, `Allowance.active` and
  `Task.due_date` all sat outside it, and all three are worse than a
  re-priced quantity: they **erase** history rather than re-judging it.
  Resolved by widening the test to *anything
  `mark(day) = satisfied ÷ required` reads* (**LVTM-0024**), which is phrased
  against a shipped formula so it cannot drift from the thing it protects.

- **"Editing a commitment" was one operation covering two opposite claims.**
  Changing a bound may mean *from now on, 2100* or *it was never 2400, I
  mistyped it* — the first must leave history untouched, the second must
  re-fold it. Treating them as one operation makes whichever is chosen as the
  default silently wrong half the time. Resolved as **Supersede** and
  **Correction** (**LVTM-0025**), two named acts, kept visibly separate in the UI and never inferred from the size
  of the change.

- **"Workout"** was used for both the thing you intend to do and the thing you
  did — resolved as two entities: a **Card** is the plan and lives on the
  Program; a **Session** is the record and holds its own frozen copy of that
  plan. The load-bearing consequence is that editing a Card cannot change a
  Session, which is what lets the Program stay mutable with no version table.
- **"The bot builds the next version of the exercise"** — resolved: it does
  not. The **progression fold** builds every number, in Python, from the Set
  log; the LLM writes prose and proposes a whole-block Program diff at a Block
  boundary. `coaching_note`'s stored-artifact exemption covers prose because
  prose cannot be re-derived, and a weight can
  ([LVTM-0033](./docs/adr/0033-progression-is-a-fold-not-a-coach.md)).
- **"Proper attention to all body parts"** was reached for as a *frequency*
  question — resolved as **Coverage**: weekly Sets per muscle group against a
  band. Volume-equated trials find no independent frequency effect, so "did I
  hit chest twice this week" is a question this system deliberately cannot
  answer and loses nothing by not asking.
- **"Assessment"** was proposed as a step between the ramp-in and the first
  real Program — resolved as **nothing to build**. A working weight is found by
  picking a load you finish at RIR 2–3, so two weeks of load-finding *is* the
  baseline, arriving as a by-product of the Set log. A separate testing session
  would add risk and reveal nothing the log did not already hold.
