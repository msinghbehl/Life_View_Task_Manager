# LVTM-0037 — The Countdown is a fourth push kind

Decided 2026-11-14 in the grilling session for
[147 — Make the gym commitment loud](../../updates/shipped/147-make-the-gym-commitment-loud.md).
**Amends [LVTM-0015](./0015-a-push-is-a-question.md): the push kinds go from
three to four.** The test for the other three is unchanged.

**A Countdown is sent every morning, 06:00–07:00, on its own, for the
soonest-due Dated Goal the user has switched on "Count down every morning",
leading with that Goal's current Checkpoint. It is a fact, deliberately
pushed.**

## The argument against the stated number

LVTM-0015 holds pushes at three because each interrupt spends the scarcest
resource here. The user weighed that and chose to spend it: after a
four-week gap with no gym session (2026-10-12 to 11-08), the commitment they
care most about needs to be **unmissable and alone**, not one bubble among a
Check-in's questions and quote. Salience was the point, and a line inside
the Check-in was offered and refused, as was a standalone first bubble of
the Check-in (one buzz). LVTM-0031 already let a fact about your own effort
justify the morning push; this goes one step further and gives that fact
its own push.

## What keeps it from becoming noise

- **One subject, opt-in.** Only Goals switched on count down; with none on,
  nothing sends. It never grows a second subject on its own.
- **Escalation, never volume** (LVTM-0021's rule, applied to a push): one
  message a day, its colour 🟢 on pace → 🟠 at risk → 🔴 only for a real
  miss (a gym week that can no longer be met, an exercise past its 2-week
  window without a Gain, a Checkpoint passed un-met). Red keeps meaning
  failure (LVTM-0036).
- **Its own window**, which is also its quiet-hours rule, and dedupe on
  `notifications_sent` keyed `(countdown, goal, day)` like every push.

## Considered options

- A Check-in line (no new kind): refused, too easily lost among questions.
- The Check-in's first bubble, carrying its one buzz: refused, the user
  wants it independent of the Check-in.
