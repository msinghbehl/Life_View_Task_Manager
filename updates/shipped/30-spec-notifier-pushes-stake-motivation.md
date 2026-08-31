# 30 — Spec: The notifier — three pushes, Stake & Motivation

Status: ready-for-agent
Type: spec
Phase: 9 of 10

Blocked by: [29 — The Telegram bot](./29-spec-telegram-bot-classifier-and-operations.md)

Vocabulary: [CONTEXT.md](../../CONTEXT.md) → *Notification surface*.
Governing ADRs: [LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md),
[LVTM-0015](../../docs/adr/0015-a-push-is-a-question.md),
[LVTM-0023](../../docs/adr/0023-stake-is-a-tier-not-a-magnitude.md);
inherited **TIQ-0003**.

## Problem Statement

**Notification fatigue is the failure mode that kills this product**, and the
predecessor's ADR said so explicitly, permitting exactly two pushes.

By the time this was specified, ⚠️ **eighteen** candidate pushes had
accumulated — every earlier ticket had added one without anyone noticing the
count. The reason they accumulated is that *"notification"* was covering four
different prices at once: a scheduled digest, an interrupt, a line inside a
digest, and a figure you had to go and look at.

A list of permitted pushes must be defended item by item forever, and loses.

## Solution

Replace the enumeration with a **test that generates the list**: ⚠️ **a push is
a question; a fact is never pushed** (LVTM-0015). Everything else reaches you
by **Receipt**, a **Check-in line**, **Today** or the **Growth view**.

That yields exactly **three** push kinds — **Check-in**, **Last Call**,
**Reminder** — and ⚠️ **that number does not grow with the system.**

## User Stories

1. As the single user, I want to be interrupted only by things needing an
   answer, so that I never learn to ignore the app.
2. As the single user, I want a level-up *not* to interrupt me, so that
   "important" and "answerable" stay different tests.
3. As the single user, I want a morning **Check-in**, so that the day starts
   with what needs deciding.
4. As the single user, I want at most three questions in it, so that it is a
   form I actually fill in.
5. As the single user, I want them ranked by what the answer **does**, so that
   the most repairable thing comes first.
6. As the single user, I want a `+N more →` link, so that a busy day is not
   truncated into invisibility.
7. As the single user, I want no Check-in at all on a quiet day, so that
   silence is meaningful.
8. As the single user, I want fact lines beneath the questions, so that a
   spent shield or a broken streak still reaches me without being answerable.
9. As the single user, I want the whole Check-in answerable on one phone
   screen, so that I never scroll to reach the buttons.
10. As the single user, I want each question in its own bubble with its own
    keyboard, so that I can never mis-tap an answer onto the wrong question.
11. As the single user, I want only the first bubble to buzz, so that it is
    still **one** interruption.
12. As the single user, I want an evening **Last Call** only when something
    will close un-met, so that the evening is quiet by default.
13. As the single user, I want a question about the present asked in the
    evening rather than at 08:00, so that it arrives in the one hour it is
    useful.
14. As the single user, I want a **Reminder** 30 minutes before a timed Task,
    so that a scheduled thing reaches me at the right moment.
15. As the single user, I want a dated Task with no time to get no reminder, so
    that the day-ahead line covers it instead.
16. As the single user, I want nothing to push outside its window, so that no
    do-not-disturb setting is needed.
17. As the single user, I want a missed run to be silent, so that a server
    hiccup does not deliver yesterday's morning at 4pm.
18. As the single user, I want yesterday's questions to reappear today for
    free, so that a missed night costs me nothing.
19. As the single user, I want a **Backfill** ranked above everything, so that
    the one question that can undo a loss comes first.
20. As the single user, I want a shielded miss to drop out of the ranking, so
    that I am not asked about something already absorbed.
21. As the single user, I want a motivational quote on my Check-in, so that
    something lifts the morning.
22. As the single user, I want a clip on my Last Call, so that the evening push
    has a different texture.
23. As the single user, I want motivation drawn from my **own history**, so
    that "47 days running — your best ever" is possible and inexhaustible.
24. As the single user, I want no repeats within 30 days, so that the library
    does not feel small.
25. As the single user, I want a monthly **coaching note** in full on the 1st,
    so that once a month I get prose rather than questions.
26. As the single user, I want a repaired month's note regenerated and
    appended, so that it stops quoting numbers that have moved.

## Implementation Decisions

### The rule that generates the list

⚠️ **The test for the scarce tier is one question: *does this need an answer
from me?*** Deliberately **not** importance — a level-up is important and needs
nothing back. **Importance decides what is worth showing; only answerability
decides what is worth interrupting for.**

The four surfaces, kept separate so they cannot blur back together:

```
Push            an unrequested interruption — the rationed tier, 3 kinds
Receipt         rides the write that caused it              (phase 8)
Check-in line   a fact inside a push you were already getting
Today / Growth  a figure you go and look at                 (phase 7)
```

### Check-in

- **Morning, delivered in a window of 08:00–11:00**, and ⚠️ **only when it has
  content**.
- **At most three answerable questions**, ranked by **Stake**, plus
  `+N more →` to `/inbox` for the rest.
- ⚠️ **Exactly three things are questions:** a **Backfill**, an **Overdue
  Goal**, and a **due Review**. Everything else is a fact line, a Receipt, or
  belongs to the Last Call — *a question about the present is noise at 08:00.*
- **Fact lines:** a spent Shield, a broken streak, a **Pace** projection, the
  two queue counts, the day-ahead line.
- ⚠️ **Delivered as paired bubbles, not one message:** a silent context bubble,
  then **each question in its own bubble with its own unambiguous keyboard
  directly beneath it**, then a silent trailer holding the fact lines and the
  quote. **Only the first bubble buzzes**, so it is still one interruption.
  *(Telegram inline keyboards attach below a whole message, so a shared
  keyboard would force every fact line and the quote above the buttons.)*
- ⚠️ **The three-question cap is a layout constraint, not a suggestion.** The
  whole Check-in must be answerable on one phone screen; if it needs scrolling
  to reach the buttons, the design is wrong, not the cap.
- ⚠️ **On the 1st the quote is replaced by the monthly coaching note, in
  full** — prose where questions usually are, and the Check-in most likely to
  be read slowly.

### Last Call

- **Evening, window 21:00–23:00**, sent ⚠️ **only when something will close
  un-met tonight** — an un-logged Habit period, an unreached **Floor**.
- **At most three at-risk questions**, plus a Motivation **clip**.
- ⚠️ **It needs no ranking of its own:** every candidate is in Stake's
  *prevent* tier by construction, so the tier term is constant and **only
  magnitude bites**.
- Same paired-bubble delivery; the clip rides the trailing silent bubble where
  the quote would sit.

### Reminder

- ⚠️ **The only push permitted to break the two scheduled windows**, because it
  is the only event neither caused by a write nor knowable at a fixed hour.
- **Fires 30 minutes before a Task that has a date *and* a time**, overridable
  per Task in the web UI, carrying `[Done]` and `[Snooze]`.
- ⚠️ **A dated Task with no time gets nothing** — the Check-in's day-ahead line
  covers it.
- ⚠️ **Load-bearing:** since Calendar was dropped, the Reminder no longer
  *shares* the job of surfacing a timed Task — **it is the only thing doing
  it.**

### Stake

⚠️ **A tier, not a magnitude** (LVTM-0023). Questions sort by **what the answer
does**:

```
repair    a Backfill        the record is wrong right now
prevent   a Review due      a state change arrives at a known boundary
exit      an Overdue Goal   nothing is getting worse
```

- **Magnitude breaks ties only *inside* a tier**, and the magnitude is the
  realized **loss** — `SHARE × Σ xp_delta` over the streak. ⚠️ A **Shield**
  therefore **legitimately drops stake to zero**.
- ⚠️ **Never rank by forgone XP.** It misprices **all three**: an Overdue Goal
  scores zero (it has no XP cost by design), a Review has no economic event at
  all, and a Backfill's XP is already spent.
- **An Overdue Goal's dedupe key is its target date**, so it reappears only if
  you **Extend** — which makes an extension the thing that re-earns the
  question. ⚠️ An aging Overdue Goal therefore **fades structurally, with no
  decay rule**. Safe only because Today's Alert zone is uncapped.

### Windows

- ⚠️ **A window is a delivery range rather than an instant.** A run that misses
  its start still sends inside the window; **past it the slot is skipped in
  silence** and its questions **reappear tomorrow, free**, because nothing
  derived is stored and they are simply re-derived.
- ⚠️ **The window is also the quiet-hours rule** — nothing pushes outside one —
  **so no do-not-disturb setting exists.**
- ⚠️ **The nightly job is a pure notifier, not a state mutator** (LVTM-0006).
  **A missed night is a non-event.** Do not build catch-up or replay.

### Motivation

- ⚠️ **Rides an existing push rather than being one.** A quote is the purest
  *fact* in the system — it carries no information about your data — so it can
  never push on its own.
- **Three sources**, and ⚠️ **the first is not a library at all**:
  1. **Derived history** — *"47 days running — your best ever"*, *"12 lbs down
     since March 4th"*. A fold: free, and **impossible to exhaust**.
  2. A **quote** repository.
  3. A **clip** repository.
- ⚠️ **Clips store a Telegram `file_id`, not a video.** The bot re-sends by id
  forever, so the VPS grows no disk and takes no new network dependency.
- **Shown log** — append-only record of what has been sent. Rotation is
  ⚠️ **unseen first, then least-recently-shown**, on a **30-day cool-down** that
  degrades to least-recently-shown when the pool is smaller than the window.
  ⚠️ **Deliberately not a `seen` column**: that would be stored derived state,
  and worse, a flag needing a reset every cycle. **Unseen means absent from the
  fold**, which never needs resetting.

### Coaching note

- **LLM-written prose on a deterministic monthly schedule.** ⚠️ This is
  *beside* TIQ-0003's prohibition rather than against it: the ADR forbids
  model-decided **timing**, and the schedule here is fixed.
- **Stored** — the only thing in the system written down because it cannot be
  re-derived.
- ⚠️ **A repair queues a regeneration on the bot's async loop** (the receipt
  still lands immediately) and the new note **appends** for the same period.
  Latest by `created_at` is current; the superseded note stays readable.

## Testing Decisions

**What makes a good test here:** it fixes a clock and a domain state, runs the
notifier, and asserts **exactly which pushes were emitted and in what order** —
with the Telegram transport and the LLM both mocked.

Tested at the **operation/transport seam** established in phase 8.

- ⚠️ **The count test, and the reason this phase exists:** assert that the
  notifier can emit **only three kinds** of push, and that no code path
  produces a fourth. This is the assertion that stops the eighteen from
  regrowing.
- ⚠️ **The fact-is-never-pushed test:** a level-up, a Breach and a completed
  streak milestone each produce **no push** — they ride receipts or screens.
- **Stake ordering** — a Backfill outranks a Review outranks an Overdue Goal,
  ⚠️ **regardless of magnitude**; magnitude reorders only within a tier;
  ⚠️ a shielded candidate drops to zero stake; **forgone XP is never consulted**.
- **Caps** — at most three questions; the rest go to `+N more →`; ⚠️ assert the
  rendered Check-in fits the one-screen constraint.
- **Paired bubbles** — one context bubble, one bubble per question each with
  its own keyboard, one silent trailer; ⚠️ **only the first is unsilenced**.
- **Emptiness** — no Check-in on a quiet day; no Last Call when nothing will
  close un-met.
- **Windows** — a run inside the window sends; ⚠️ a run past it is **silent**,
  and the same questions appear in tomorrow's Check-in with no catch-up path;
  nothing ever sends outside a window.
- **Reminder** — fires at T−30 for a dated *and timed* Task; ⚠️ a dated Task
  with no time produces nothing; `[Snooze]` re-arms correctly.
- **1st of the month** — the quote is replaced by the coaching note in full.
- **Motivation rotation** — unseen first, then LRU; the 30-day cool-down
  degrades gracefully when the pool is smaller than the window; ⚠️ assert **no
  `seen` flag exists** and that rotation needs no reset.
- **Coaching note** — a repair appends rather than overwrites; latest by
  `created_at` is current; the superseded note is still readable.
- ⚠️ **Idempotence** — running the nightly job twice emits one set of pushes;
  skipping a night entirely leaves no residue.

**Prior art:** phase 8's mocked-transport harness; phases 3–5 fixtures for the
domain state a push is computed from.

## Validation gate

Phase 10 does not start until all hold:

- [ ] ⚠️ Exactly three push kinds are producible; a fourth is unreachable.
- [ ] Facts — level-ups, Breaches, milestones — never push.
- [ ] Stake orders by tier first; a Shield zeroes stake; forgone XP is never
      read.
- [ ] The Check-in fits one phone screen with three questions and its trailer.
- [ ] Only the first bubble buzzes.
- [ ] A missed window is silent and costs nothing; the job is idempotent.
- [ ] A timeless dated Task produces no Reminder.
- [ ] Rotation has no `seen` flag and never needs a reset.
- [ ] A repaired month appends a note rather than overwriting it.

## Out of Scope

- **Inbound message handling** — phase 8.
- **Rendering `/inbox`** — phase 7. This phase produces the `+N more →` link
  that lands there.
- **Tuning the coaching prompt's voice.** The schedule, storage and append
  rule are fixed here; the prose style is a value to set.
- **Any fourth push kind.** ⚠️ Proposing one reopens LVTM-0015, and the
  standard it must meet is *does this need an answer from me?*
- **Silencing the old bot's Digest** — phase 10, where its timing is
  load-bearing.

## Further Notes

⚠️ **The gate correction this phase owes phase 10:** the old Digest must be
silenced at **dogfood start**, not at the flip. The new Check-in *cannot be
evaluated* while a competing digest fires, and that evaluation is the entire
purpose of the dogfood window. Silencing late would blind the gate to the one
thing it exists to judge.

The discipline worth carrying forward: this subsystem went from eighteen
candidates to three not by arguing about each, but by finding a rule that
*generates* the list. When the next push is proposed, apply the rule rather
than re-litigating the count.
