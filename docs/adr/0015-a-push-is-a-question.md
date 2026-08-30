# LVTM-0015 — A push is a question; everything else rides a receipt, a Check-in line, or the dashboard

Decided 2026-08-29 in
[07 — Notifications & motivational nudges](../../updates/shipped/07-notifications-motivational-nudges.md)
(D1/D2/D3/D9/D10). **Resolves [TIQ-0003](./README.md#inherited-from-task_iq)
rather than superseding it** — the prohibition on model-decided *timing*
stands untouched.

**A push is a question. A fact is never pushed.** There are exactly **three**
push kinds — `Check-in`, `Last Call`, `Reminder` — and that number does not
grow with the system.

```
receipt          free      you sent the message; a reply costs nothing new
push             SCARCE    unrequested interrupt — the only limited resource
Check-in line    cheap     rides a message you were getting anyway
dashboard        free      you went looking

test:  does this need an answer from me?
       yes → push        no → one of the other three
```

## Why a rule, and not a list

TIQ-0003 defended against notification fatigue by **enumeration**: pushes are
strictly deterministic and *countable*, being a daily Digest and one Reminder
before a timed Task. That worked at two.

By the time 07 was opened it had **eighteen** candidates — 10 D9's Cap
breach, 13 D7's target-reached, 09's level-up, milestone and monthly coaching
note, 04's two drainable queues, and the rest. Enumeration protects nothing at
that size: whatever list came out, candidate nineteen would arrive with no
argument against itself. **A list has to be defended item by item, forever. A
rule defends itself.**

So the ADR is a test, and the list is its output.

## The test came from three decisions already saying it

Nothing here was invented. Three shipped decisions had independently reached
the same distinction in three vocabularies:

- **04 D7** puts the resulting gauge on every write receipt, so a Cap breach
  is announced at the moment of crossing — and costs nothing, because you
  were already in the chat.
- **[LVTM-0009](./0009-bot-records-events-web-configures.md)** warns that a
  nudge answerable only on a laptop is one you *train yourself to ignore*.
- **13 D7** made target-reached a **prompt** rather than an auto-close,
  because the prompt *is* the celebration.

Each is about whether the message **needs something back from you**. Naming
that axis is the whole decision.

Note what the test is *not*: importance. A level-up is important and needs
nothing back. Importance decides what is worth **showing**; only answerability
decides what is worth **interrupting for**.

## Every win rides a receipt, so nothing loses immediacy

The rule appears to gut 09 and 13 — under it, no *win* is ever its own push.
It does not, and the reason is structural rather than lucky:

**Every win in this system is caused by a write you performed.** A level-up
happens because you completed something; a target is reached because you
logged a Reading; a shield is earned because a streak advanced. The causing
write always has a surface open, so the win lands in the *same second* it
would have as a push — at zero cost.

| Event | Caused by | Rides |
|-------|-----------|-------|
| Level-up, milestone, shield earned | a Completion | its receipt (09 D13) |
| Target reached | a Reading | its receipt — 13 D7's prompt **is** the receipt |
| Cap breach | an Entry | its receipt — 04 D7 already states the gauge |
| Unclassified | a failed parse | the reply to that message (04 D8) |

09 D13 had already made this call for level-ups. This ADR is that call
generalised — and it dissolves four of the eighteen without pricing any of
them.

## The three kinds

Questions batch, because one message with three questions is **one**
interruption and three messages are three. They batch into two slots rather
than one, because 10 D9's own reasoning splits them: a question about the
**past** is answerable at any hour, while a question about the **present**
("your streak closes in three hours") is only real in the evening. Asked at
08:00 it is noise.

| Kind | Window | Conditional | Carries |
|------|--------|-------------|---------|
| **Check-in** | 08:00–11:00 | only if it has content | ≤3 questions ranked by stake, `+N more →`, fact lines, a quote |
| **Last Call** | 21:00–23:00 | only if something closes un-met | the at-risk question, a clip |
| **Reminder** | at its Task's time | per Task | `[Done] [Snooze]` |

**A good day is one push. A bad day is two.** That ceiling does not move as
the system grows.

The **Reminder** is the only kind permitted to break the schedule, because it
is the only event neither caused by a write nor knowable at a fixed hour. It
also became load-bearing after this ADR's inputs were written: 03 D9 dropped
Google Calendar, and TIQ-0003 had noted the Reminder *shared* the job of
surfacing a dated Task with a calendar event. It no longer shares it.

## Two bounds that keep it from rotting

A rule that generates a short list still fails if the messages themselves
grow without limit. Two bounds prevent that, and both reuse machinery that
already existed.

**The Check-in caps at three questions**, ranked by what stands to lose the
most today, with the remainder deep-linked to `/inbox` (05 D10). Nine
questions at 08:00 is a message nobody answers. The cap holds permanently,
however many Habits, Goals and Reviews accumulate.

⚠️ **This ADR named that ranking and never defined it.**
[LVTM-0023](./0023-stake-is-a-tier-not-a-magnitude.md) discharges it — and
the answer is *not* a magnitude at all, but a **tier**: repair › prevent ›
exit. Two corrections to the prose above follow from it. The `/inbox` link
was **broken as written** — 05 D6 built that screen for the two capture
queues, so it could not show a single one of the three things linked to it;
`/inbox` widens to *"awaiting your answer"* to make the link honest. And the
**Last Call carries up to three questions too**, not the one this ADR's table
implies — its candidates are all in the *prevent* tier, so the same function
serves it with the tier term constant.

A consequence worth stating, because it **amends
[CONTEXT.md](../../CONTEXT.md)**: an **Overdue** Goal no longer gets a
guaranteed *daily* nudge. It competes for a capped slot on stake, so it fades
on its own — no decay rule needed. That is
[LVTM-0014](./0014-structure-punishes-the-economy-rewards.md) applied
consistently. 09 gave overdue Goals **no XP cost** precisely because
structure already punishes them (permanent slip count, the 3-extension cap,
the dashboard pin); a six-week daily nag is a second punishment the same
argument rules out. **Structure punishes; the notifier does not.**

**Repeating facts are rate-limited by the dedupe key that already exists.**
03's `notifications_sent` is keyed `(kind, entity, period_start)`. Pointed at
a Pace warning, it fires **once per Allowance per period** — no threshold to
tune, no new mechanism, and it cannot decay into wallpaper because it
*structurally cannot repeat*. Pace stays non-breachable exactly as 10 D5 and
13 D4 left it.

## Windows, not instants

Each scheduled slot is a window. A run that misses its start still sends
inside it; past it the slot is skipped **in silence**, and its questions
reappear tomorrow — free, because
[LVTM-0006](./0006-nothing-derived-is-stored.md) re-derives them and nothing
was stored to lose. 03 D8 had already established that a missed run is *a late
nudge, never a wrong one*; the window is where that becomes a product rule.

**The window is also the quiet-hours rule**, so no do-not-disturb setting
exists to configure or contradict. Nothing pushes outside a window. The
Reminder is the exception only nominally — its time is one you set yourself.

## What this costs

- **No win is ever its own push.** Mitigated to near-zero by receipts (above),
  but a target reached while you are not looking at your phone is seen later
  rather than announced. Accepted: the alternative buys prominence, not speed.
- **Three questions per Check-in means a backlog can hide.** The `+N more →`
  link and the dashboard carry it, but the *push* will not nag you about
  item four. Deliberate — see the Overdue argument above.
- **Silence is ambiguous on a skipped window.** A Check-in that misses its
  window sends nothing, so silence means either "nothing was due" or "the box
  was down." Accepted because nothing is lost either way; the questions return.
- **The rule can be argued around.** Any future feature can claim its fact is
  "really a question." The defence is that the test is written down and the
  count is currently three — a fourth kind has to argue against a stated
  number, which is the thing TIQ-0003 lost when its list reached eighteen.

## Consequences

- The nightly job stays a **pure notifier** (LVTM-0006) — it folds state,
  compares against `notifications_sent`, and pushes. It still mutates nothing.
- **Every fact the notifier declines to push becomes the dashboard's job**,
  which hands [12 — Dashboard & heatmap](../../updates/shipped/12-dashboard-and-heatmap.md)
  a defined inventory rather than a blank page.
- **Silencing Task_IQ's old Digest is a migration phase gate** — 04 D13 runs
  two bots on two tokens, and the new Check-in cannot be evaluated while a
  second digest competes with it.
- The monthly **coaching note** (09 D12) is delivered in full as the Check-in
  body on the 1st, replacing that day's quote. Its timing is deterministic;
  only its prose is model-written, which is beside TIQ-0003's prohibition
  rather than against it. Its Telegram length limit is a feature — it forces
  brevity on a message that would otherwise be skimmed.
