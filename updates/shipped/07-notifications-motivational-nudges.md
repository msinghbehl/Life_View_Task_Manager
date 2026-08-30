# 07 — Notifications & motivational-nudge evolution

Status: shipped
Type: wayfinder:grilling
Assignee: msinghbehl

Blocked by: [01-domain-model-task-goal-habit](../shipped/01-domain-model-task-goal-habit.md) ✅

## Question

What does the evolved notification system look like, beyond Task_IQ's
Digest + pre-appointment Reminders? The user mentioned wanting quotes or
short motivational videos sent to jog them into action.

Specifically:
- What triggers a nudge — a streak at risk of breaking, a goal's
  countdown crossing a threshold, a stale high-priority task, something
  else?
- Where does the motivational content come from — a curated set,
  LLM-generated, pulled from an external API?
- Does this reopen Task_IQ's ADR-0003 (explicitly rejected LLM-decided
  notification timing, to avoid notification fatigue)? If so, what
  replaces that reasoning now that streaks/goals create a stronger case
  for timely, personalized nudges?

### Settled since this ticket was written — [10 — Limits & allowances](../shipped/10-limits-and-allowances.md)

10 D9 created a push trigger unlike any existing one:

- **The Cap breach fires mid-period, on crossing** — at 19:04, not at a
  scheduled hour. It is the first notification here that fires at an
  *unpredictable* moment, which is precisely the shape **TIQ-0003** warned
  about. It is still fully deterministic (a threshold crossing, not a model
  decision), so the ADR's real advice — prefer a simple deterministic rule —
  is satisfied. The open question is volume, not mechanism.
- **Shield-spend announcements** (10 D10) are a second new event, at period
  close.
- **Open, and now specifiable** (on the map's *Not yet specified*): whether
  falling behind **Pace** earns a nudge at all. 10 D5 deliberately made Pace
  informational; pushing it is this ticket's call, and it competes for the
  same budget as the breach alert.

### Settled since this ticket was written — [03 — Backend & data architecture](../shipped/03-backend-data-architecture.md)

- **The nightly job is the only scheduled sender**, it lives in the bot
  process, and it **mutates nothing** — it folds current state, compares
  against what was already sent, and pushes
  ([LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md)).
- **`notifications_sent` is the dedupe mechanism**, keyed
  `(kind, entity, period_start)`. This ticket owns what `kind` values
  exist. Because the job writes nothing else, re-running it is harmless —
  the guard exists purely so you are not texted twice.
- **A missed run is a late nudge, never a wrong one.** State is derived, so
  a box reboot at 11:58pm leaves streaks correct at 8am. That means catch-up
  behaviour is a *product* choice — silently skip a stale nudge, or send it
  late — not a correctness constraint.
- ⚠️ **Google Calendar is gone** (03 D9). TIQ-0003's "one Reminder before a
  timed Task" is now the *only* thing putting a dated Task in front of you
  at the right moment — it used to share that job with a calendar event.
  That raises the stakes on the reminder rules this ticket defines.
- **Push is Telegram-only.** With no public port and no web push
  ([LVTM-0005](../../docs/adr/0005-single-vps-sqlite-tailscale.md)), the
  bot is the notification channel. The web UI cannot nudge you.

## Settled since this ticket was written — [04 — Telegram bot evolution](../shipped/04-telegram-bot-evolution.md)

- **A nudge must be answerable in place, where an answer exists** (04 D5,
  [LVTM-0009](../../docs/adr/0009-bot-records-events-web-configures.md)).
  The bot may accept answers to questions it asked — Goal
  Achieved/Extend/Missed, a Habit check-off — because a daily nudge you can
  only answer by opening a laptop is one you train yourself to ignore, and
  an ignored nudge is worse than none: it spends attention and buys
  nothing. This ticket still owns *what* is pushed and *when*; 04 only
  guarantees the reply path exists.
- ⚠️ **Notifications address the new bot's chat, not Task_IQ's** (04 D13).
  Cutover runs **two bots on two tokens**, since Telegram permits one
  long-poll consumer per token. During overlap Task_IQ's scheduler is still
  live and still texting its own chat — so "did I get nudged twice?" is a
  real cutover question, and silencing the old bot's digest is a phase gate
  for [08](../backlog/08-migration-phased-cutover-plan.md) to place.
- **Two drainable queues now need surfacing, not one**: `Unsorted` (02 D7)
  and **Unclassified** (04 D8, raw text held after the classifier failed).
  Whether either earns a *push* — as opposed to a dashboard count — is this
  ticket's call.
- **The Pace question is unchanged and still lands here.** 04 D7 makes the
  figure visible on demand via `/remaining` and on every write receipt, but
  deliberately does not push it. Whether "$30 left and it's only the 8th"
  is *pushed* remains open, on the same nudge budget as the D9 breach alert.
- **A breach alert has a natural carrier now.** 04 D7 has every write
  receipt state the resulting gauge, so a Cap crossing is already announced
  at the moment of crossing *for the Entry that caused it*. What is left
  for this ticket is whether anything additional fires — and note the
  breach is already visible without a separate push.

## Settled since this ticket was written — [05 — View grammar & widget kit](../shipped/05-view-grammar-and-widget-kit.md)

**Every nudge can deep-link to the exact question it is about.** 05 D10 puts
a view's whole question in its URL, so a breach alert links to that gauge's
Area view with the range already applied, and an Overdue Goal nudge links to
that Goal in context — no "open the app and find it" step.

That interacts with LVTM-0009's nudge-answer clause: a push can now offer
*answer in chat* **and** *see it in context* as two distinct affordances,
rather than the second being unavailable because there was nowhere precise to
send you.

Also relevant: 05 D8 makes **unreachable a named state** ("you're off
Tailscale"). A notification whose link lands on that screen is not broken —
but it is worth knowing that a pushed link is reachable exactly when
Tailscale is, whereas the Telegram text fallback (04 D7) always is.

## Settled since this ticket was written — [13 — Measured Goals](../shipped/13-measured-goal-reading-log.md)

13 hands this ticket **one new event and one widened old question**.

- **Target reached** (13 D7) is a concrete event to price, and notably the
  **first *win* nudge in the system** — everything TIQ-0003 contemplated, and
  everything 10 D9 added, is a warning or a reminder. 13 deliberately did
  *not* auto-close the Goal, on the grounds that the prompt **is** the
  celebration; that makes the nudge load-bearing rather than decorative, and
  it fires at an unpredictable moment, like the breach alert.
- **There are now two Paces.** The map's open question — *does falling behind
  Pace earn a nudge?* — was written about **Allowance** Pace. 13 D4 added
  **Goal** Pace (`(target − current) ÷ weeks left`, Dated Goals only), which
  has the same informational-never-breachable character. Decide them together
  or decide them differently, but do not answer one and leave the other
  implied.
- **Measured Goals never streak** (13 D5), so there is no new streak-loss
  nudge here. If a weigh-in cadence wants nudging, it is a **Habit** linked to
  the Goal, and it uses the Habit nudges this ticket already owns.

### Settled since this ticket was written — [09 — Progression system](../shipped/09-progression-xp-levels.md)

Three new events land on this ticket's nudge budget, and one of them changes
what this ticket is deciding.

- **Two new *win* nudges**: **level-up** and **milestone reached** (streak
  10/25/50/100 and every 100 after). They join 13 D7's target-reached, so wins
  are now a real category rather than a single exception — worth deciding
  whether they share a budget with warnings or have their own.
- ⚠️ **The monthly coaching note is the first push whose *body* is
  LLM-written**, not merely LLM-timed (09 D12). TIQ-0003 rejected LLM-decided
  *timing*; this is a step past what that ADR contemplated, and the call is
  this ticket's. The note is generated once at period close and stored, so
  the push is a delivery decision, not a generation one.
- **09 D13 already fixed the bot's read surface** and this ticket should not
  reopen it: XP rides on **write receipts**, level-ups and shields are
  **announced**, and there is no `/xp`, no `/level` and no Area breakdown in
  chat. What remains here is only what gets *pushed unprompted*.

Note the asymmetry 09 introduced deliberately: because losses now attach only
to broken streaks, there is **no overdue-Goal XP poke to send** — an overdue
Goal costs nothing in the economy, so any nudge about it is structural, not
economic.

## Resolution — 2026-08-29

The ticket arrived holding **eighteen** candidate push kinds, against
TIQ-0003's original **two**. Its instinct was to price them one at a time,
and every "Settled since this ticket was written" section above added
another to the pile. Pricing them individually was never going to work:
whatever list came out, feature nineteen would arrive with no argument
against itself, and TIQ-0003's defence — *pushes are strictly deterministic
and enumerable* — protects nothing once the enumeration is twenty long.

So the ticket does not answer "which of these eighteen?" It answers **what
sorts them**, and the sort collapses eighteen to **three**.

The reframing came from noticing that three shipped decisions were already
saying the same thing in three different vocabularies:

- 04 D7 announces a Cap breach **on the write receipt** — it cost nothing,
  because you were already in the chat.
- LVTM-0009 warns that a nudge you can only answer on a laptop is one you
  **train yourself to ignore**.
- 13 D7 made target-reached a **prompt** rather than an auto-close, on the
  grounds that the prompt *is* the celebration.

All three are about the same axis: whether the message **needs something
back from you**.

---

### D1 — A push is a question; everything else is a fact

**A push is a question. A fact is never pushed.**

That is the whole rule, and it generates the list instead of being one.
It resolves into **four surfaces at four different prices**:

| Surface | Price | Why |
|---------|-------|-----|
| **Receipt** | free | You sent the message. Answering it costs no attention you had not already spent. |
| **Push** | **scarce** | Unrequested interruption. The only genuinely limited resource here. |
| **Check-in line** | cheap | Rides a message you were getting anyway. |
| **Dashboard** | free | You went looking. |

The test for the scarce tier is one question: **does this need an answer
from me?** Not "is it important" — importance is what makes something worth
*showing*, not worth *interrupting for*. A level-up is important and needs
nothing back. An un-logged Habit closing in three hours is a question.

This is recorded as
[LVTM-0015](../../docs/adr/0015-a-push-is-a-question.md).

**What it kills, and why that is not a loss.** Under D1 no *win* is ever its
own push — not level-up, not milestone, not target-reached. That looks like
it guts 09 and 13's contributions until you trace the causes: **every win in
this system is caused by a write you performed.** A level-up happens because
you completed something. A target is reached because you logged a Reading. A
shield is earned because a streak advanced. In every case a surface is
*already open* — the receipt — so the win lands in the same second it would
have as a push, and costs nothing. 09 D13 had already made exactly this call
for level-ups; D1 is that call generalised.

The generalisation reaches further than 09 used it:

| Event | Caused by | Rides |
|-------|-----------|-------|
| Level-up, milestone, shield earned | a Completion | its receipt (09 D13) |
| **Target reached** | a Reading | its receipt — 13 D7's prompt **is** the receipt |
| **Cap breach** | an Entry | its receipt — 04 D7 already states the gauge |
| **Unclassified** | a failed parse | the reply to that very message |

Four of the eighteen dissolve on inspection. None of them needed a push;
they needed a *carrier*, and each already had one.

---

### D2 — Two scheduled slots: a morning Check-in, an evening Last Call

Batching the questions is what makes them affordable — one message with
three questions is **one** interruption; three messages are three. But the
questions do not all batch into the same message, because 10 D9's own
reasoning splits them:

- **Questions about the past** are answerable at any hour. *Did you go to
  the gym yesterday? This Goal is overdue — Achieved, Extend or Missed? A
  Review is due.*
- **Questions about the present** have exactly one useful hour. *Your streak
  closes in three hours and nothing is logged.* Asked at 08:00 that is
  noise — the day has not happened yet. It is only a real question in the
  evening, which is 10 D9's principle exactly: fire when the nudge can still
  change the outcome.

So there are two slots:

**Check-in** — the past and the day ahead. **Last Call** — what closes
tonight un-met.

**Both are conditional.** The Check-in sends only if it has content; the
Last Call sends only if something is genuinely at risk. LVTM-0006 makes this
free — the job folds current state and pushes what is there, mutating
nothing. **A good day is one push. A bad day is two.** That is the ceiling,
and it does not move as the system grows.

---

### D3 — Three push kinds, and only one may break the schedule

D1 and D2 leave exactly one event that is neither caused by a write nor
knowable at a scheduled hour: the **pre-Task Reminder**, whose trigger is a
clock time you set in advance.

It is also the one that got *more* load-bearing since this ticket was
written. 03 D9 dropped Google Calendar, and TIQ-0003 noted the Reminder used
to **share** the job of putting a dated Task in front of you with a calendar
event. It no longer shares it. It is the only thing doing it.

**The complete push list:**

| Kind | Fires | Conditional? |
|------|-------|--------------|
| **Check-in** | morning window | yes — only with content |
| **Last Call** | evening window | yes — only if something is at risk |
| **Reminder** | before a timed Task | per Task |

Nothing else pushes, ever. **Eighteen candidates, three kinds.**

⚠️ Note what this does to TIQ-0003, because it is the opposite of what the
ticket expected. The ticket asked *"does this reopen ADR-0003?"* and assumed
the answer was yes. It is **no**. TIQ-0003 gains **one** kind, not sixteen,
and its actual prohibition — model-decided timing — is not touched anywhere
in this resolution. The ADR is **resolved, not superseded**.

---

### D4 — The Motivation library: derived stakes, curated quotes, curated clips

The original ask was quotes or short videos "to jog me into action." D1
makes that awkward on purpose: a quote is the *purest* fact in the system —
it does not even carry information about your own data — so under D1 it can
**never** be its own push. It has to ride something.

Three sources ship, and the first is the one the repo was already built for:

**1. Derived history.** The most motivating sentence this system can produce
is one it can already compute: *"47 days running — your best ever."*
*"12 lbs down since March 4th."* Specific, true, impossible to get bored of,
and free — 09's windowed XP is literally *"how far have I come from that
time."* These are not a library; they are a fold.

**2. A curated quote repository.** A quote is text, so it needs a prefix to
disambiguate from capture (04's `G/H/A/E` convention).

**3. Curated short clips.** Video needs **no prefix** — nothing else in this
system takes video, so a clip sent to the bot is unambiguous.

**Storage is free, via a trick Telegram gives away.** Sending media to a bot
returns a `file_id`, and the bot can re-send by that id forever without
re-uploading. So the library stores **an id and a caption, not a video** —
no disk growth on the VPS, no external API, no bill, and no new network
dependency in a system that currently has exactly one (OpenRouter).

**Adding is capture; curating is web.** Sending the bot a clip or a quote
records content, so it is capture and stays in chat. Retiring, editing and
reordering the library define what is *tracked*, so they are web
(LVTM-0009).

**Rotation never stores `seen`.** A `seen` boolean is derived state, and
worse, a flag you would have to reset on every cycle — LVTM-0006 forbids
both. The append-only form is a **`motivation_shown` log**: unseen means
*absent from the fold*, and cycling is **least-recently-shown**, which never
needs resetting and gives the "show me new ones, then cycle the old ones
back" behaviour for free.

```
motivation       { id, kind: quote|clip, body|file_id, caption?,
                   area_id?, added_at, retired_at? }
motivation_shown { id, motivation_id, slot, shown_at }

next  =  unseen (no row in log), else least-recently-shown
         30-day cool-down, degrading to LRS when the pool is
         smaller than the window
```

**The Area tag is optional**, and selection prefers a match then falls back
to the untagged pool — so a five-item library still works on day one, which
a required tag sliced six ways would not.

---

### D5 — Quote on every Check-in, clip on the Last Call

The lighter medium opens every morning; the heavier one is reserved for the
moment something is actually about to be lost.

This is self-limiting **by construction**, which is what makes a small
library viable. The Last Call is already conditional, so on a good week you
see no clips at all and they keep their force. Burn rate is ~30 quotes and
~4 clips a month, not ~60 of each.

It also puts the clip where "jog me into action" means something: next to
*"47 days running,"* three hours before it ends.

---

### D6 — The coaching note is the Check-in body on the 1st, in full

09 D12's monthly note is ⚠️ the first push in this system whose **body** is
model-written. Under D1 it is a fact, so it cannot be its own push — it
rides the Check-in. **How** it rides is the decision, and 05 D8 sharpens it:
a link needs Tailscale, Telegram text always arrives. A monthly note behind
a link is a note you read when convenient, which is to say never.

So on the 1st, the note **replaces the quote** and is delivered in full,
with a deep link underneath to the growth panel for the numbers.

**The length limit is the feature.** It must fit a Telegram message, which
forces the model to be short and specific rather than producing a wall of
encouragement you skim. A note that cannot be skimmed is a note that gets
read.

If the generation call fails, no line appears. 03's rule covers it — a
missed nudge is late, never wrong — and nothing is lost.

**On TIQ-0003, precisely.** The ADR rejected **LLM-decided timing**: a model
choosing *when* to interrupt you, which is unbounded and unauditable. Here
the timing is period close, monthly, deterministic, landing in a slot that
already exists. Only the prose is generated — once, stored, inspectable
after the fact. The prohibition survives untouched; what is new sits beside
it rather than against it.

---

### D7 — Pace earns one Check-in line, once, and only on a projected miss

The map carried this as an open question for **two** Paces — Allowance
(10 D5) and Goal (13 D4) — and 13 required they be decided together.

D1 answers half of it before the question is asked: Pace is a fact, so it
**never** pushes and **never** becomes breachable. 10 D5 and 13 D4 stand
untouched.

The live risk was the other half. A budget you are nominally "behind Pace"
on for twenty days a month produces twenty identical lines, and a daily
mention makes a non-breachable gauge into a soft breach through the back
door — exactly what 10 D5 refused.

**The rate-limiter already exists.** 03 keys `notifications_sent` on
`(kind, entity, period_start)`. Point that at Pace and it fires **once per
Allowance per period** with no threshold to tune and no new machinery:

- **Allowance Pace** — once per Allowance per period, only when the
  arithmetic projects an actual miss.
- **Goal Pace** — once per Goal per week, same condition. Goals have no
  period, so the week is the natural key.

It cannot decay into wallpaper because it **structurally cannot repeat**.

---

### D8 — Reminder: timed Tasks, 30-minute default, web override, answerable

- **Qualifies**: a Task with a due date **and a time**. A Task due today
  with no time needs nothing — the Check-in's day-ahead line already covers
  it, for free.
- **Lead**: 30 minutes by default, overridable per Task **in the web UI**.
  LVTM-0009 puts configuration on the web, so chat capture stays fast and
  takes the default — which is why the default has to be right on its own.
- **Count**: exactly one.
- **Answerable**: carries `[Done]` and `[Snooze]`. This is not decoration —
  LVTM-0009's clause is that a nudge you cannot answer in place is one you
  learn to ignore, and a reminder is the push most likely to arrive while
  your hands are full.

---

### D9 — The Check-in carries at most three questions, ranked by stake

D2 makes questions cheap by funnelling them into one message. Nothing in D2
**bounds** that message, and unbounded is how it dies: three Overdue Goals,
four Habits and two due Reviews is nine questions at 08:00, and nobody
answers nine questions at 08:00.

**At most three answerable questions**, chosen by what stands to lose the
most today — a 47-day streak outranks a Goal that has been overdue for a
month — with a tail line deep-linking the remainder to `/inbox` (05 D10).

The message stays answerable on a phone in one screen, and the bound holds
**permanently**, however much the system grows.

⚠️ **This amends CONTEXT.md.** The **Overdue** entry currently promises a
Goal "pins to the top of the dashboard with a **daily nudge**." Under D9 it
does not: it competes for a capped slot on stake, so an aging Overdue Goal
**fades on its own** with no decay rule written for it.

That is not a softening — it is LVTM-0014 applied consistently. 09 gave
overdue Goals **no XP cost at all** precisely because *structure already
punishes them*: the permanent slip count, the 3-extension cap, the dashboard
pin. A daily nag for six weeks is a second punishment the same argument
rules out. **Structure punishes; the notifier does not.**

---

### D10 — Slots are windows, and the window is the quiet-hours rule

03 D8 explicitly handed this over: state is derived, so *a missed run is a
late nudge, never a wrong one* — catch-up is a **product** choice.

Each slot is a **window**, not an instant:

| Slot | Window |
|------|--------|
| Check-in | 08:00 – 11:00 |
| Last Call | 21:00 – 23:00 |
| Reminder | any time — you chose it |

A run that misses its start still sends **inside** the window. Past it, the
slot is skipped **in silence**, and its questions simply reappear tomorrow —
free, because LVTM-0006 re-derives them and nothing was stored to lose. A
reboot at 07:55 that comes back at 09:10 sends normally; one that comes back
at 14:00 sends nothing, and a "good morning, here is your day" at 2pm is
correctly never sent.

**The window doubles as quiet hours, so no do-not-disturb setting exists.**
Nothing may push outside a window. The Reminder is the deliberate exception,
and it is not really one — its time is a time you set yourself.

---

### `notifications_sent` kinds — the enum this ticket owns

03 gave the table and its key; this ticket owns the values. Note it holds
**more than the three push kinds**: the last three exist purely so
`(kind, entity, period_start)` rate-limits *lines inside* a Check-in.

| `kind` | `entity` | `period_start` | Guards |
|--------|----------|----------------|--------|
| `checkin` | — | date | one Check-in per day |
| `last_call` | — | date | one Last Call per day |
| `reminder` | `task_id` | due datetime | one Reminder per Task |
| `pace_allowance` | `allowance_id` | period start | **once per period** (D7) |
| `pace_goal` | `goal_id` | week start | **once per week** (D7) |
| `coaching_note` | — | month start | one note per month (D6) |

`motivation_shown` is deliberately **its own table**, not a `kind` here — it
tracks content rotation, not notification dedupe, and its fold answers a
different question ("what have I not seen?").

---

### The two queues (04's handoff)

04 asked whether `Unsorted` and **Unclassified** earn a push. Under D1
neither does, but for different reasons, and the difference matters:

- **Unclassified** is *lost capture* — you told the bot something and it did
  not land. It already rides the **receipt** of that very message, with
  04 D8's Retry button. It is answered at the moment of failure, which is
  the only moment you still remember what you meant.
- **`Unsorted`** is batch curation, which LVTM-0009 puts on the web and 05
  deliberately routes to `/inbox`, **outside** the view grammar. It is not a
  single answerable question, so it is not a Check-in *question*.

Both appear as a **Check-in tail line** with a count and a deep link when
non-empty. Never as a question, never as a push.

---

### Downstream effects on other tickets

- ⚠️ **[CONTEXT.md](../../CONTEXT.md) — the `Overdue` entry is amended by
  D9.** "Pins to the top of the dashboard with a daily nudge" becomes the
  dashboard pin plus a **stake-ranked, capped** Check-in question. Amended
  in this commit.
- **[TIQ-0003](../../docs/adr/README.md) moves from *deliberately reopened*
  to *resolved*.** It gains one push kind and keeps its prohibition. Updated
  in this commit.
- **[06 — UI mockups](../backlog/06-ui-mockups.md)** inherits three surfaces
  to draw that it did not have: the Check-in and Last Call **message
  layouts** (Telegram, not web — but they are designed artifacts and the
  three-question cap is a layout constraint), and the **motivation library**
  management screen. The `+N more →` tail link lands on `/inbox`, which 06
  already owns.
- **[12 — Dashboard & heatmap](../backlog/12-dashboard-and-heatmap.md)** now
  knows what it must carry, because D1 pushed every *fact* onto it: Pace
  figures, XP, the coaching note archive, the two queue counts. Anything the
  notifier declines to push is 12's problem by construction.
- **[08 — Migration](../backlog/08-migration-phased-cutover-plan.md)** gets a
  concrete phase gate it was owed: 04 D13 leaves **two bots on two tokens**
  and Task_IQ's own scheduler still texting its own chat. **Silencing the
  old Digest is the gate** — until it fires, "did I get nudged twice?" is a
  real daily experience, and the new Check-in cannot be evaluated while a
  second digest competes with it.
- **[11 — Area views](../backlog/11-area-views-spec.md)** is untouched. The
  optional Area tag on motivation items (D4) reads the Area list but adds
  nothing to a view.
- **09, 13, 10, 04, 05 are all confirmed unchanged.** Every handoff those
  tickets left here was answered *without* amending them: 09 D13's bot read
  surface holds, 13 D7's prompt holds (it is the receipt), 10 D5 and 13 D4's
  non-breachable Pace holds, 04 D7's receipt gauge holds, 05 D10's deep
  links are used as designed.

### New ADR

- **[LVTM-0015](../../docs/adr/0015-a-push-is-a-question.md)** — A push is a
  question; facts ride a receipt, a Check-in line, or the dashboard. Three
  push kinds, bounded permanently. Resolves TIQ-0003 rather than superseding
  it.
