# 07 — Notifications & motivational-nudge evolution

Status: ready-for-human
Type: wayfinder:grilling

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
  for [08](./08-migration-phased-cutover-plan.md) to place.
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
