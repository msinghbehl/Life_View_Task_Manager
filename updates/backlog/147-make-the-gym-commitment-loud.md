# 147 — Make the gym commitment loud: days left, every morning and on screen

Status: backlog, **parked until after 145** (user, 2026-11-11). Needs a
grilling session before any spec.

## The user's idea, in their words (2026-11-11)

> build a more urgent system for the gym module and gym habit overall, I want
> its streak and number of days to be more loud and visible as a reminder
> that I only have this many days and i am wasting days by not going, so
> every morning I would get a notification with big red number of days left
> to meet my gym goal and also in the app it would be more stuck out and
> something easily noticeable so that it keeps me on my toes to eat right too.

So the wants are:

1. A **morning notification** with a big, red "days left to meet the gym goal".
2. The gym streak and days-left **far more prominent in the app**.
3. The urgency should also carry over to **eating right** (the calorie Cap).

## What the existing decisions say (to settle before building)

- **LVTM-0015, a push is a question; a fact is never pushed.** There are
  exactly three push kinds (Check-in 08:00–11:00, Last Call, Reminder).
  "N days left" is a fact, so a fourth daily push kind is out unless argued
  against the stated number. Likely route: make it a **Check-in line**, which
  already lands every morning that has content, or a **Check-in question**
  ("Gym today? 2 sessions left, 3 days left this week") ranked by stake
  (LVTM-0023). LVTM-0031 already lets effort justify the morning push.
- **LVTM-0021, Today's alert zone admits by rule:** "a persistent, decaying
  condition that nothing will re-announce", and urgency is expressed by
  **escalation, never volume** or a tuned count threshold. A behind-pace gym
  week may qualify where "N days left" on every day would not. Test it
  against the rule.
- **LVTM-0036, one visual language:** `--bad` (red) is reserved for breaches
  and real failures, and the amber signal marks your own activity. A "big
  red number" every morning spends red on a non-failure. Options: red only
  once the week can no longer be met, which is a real failure, plus
  escalating weight and size before that.
- **What is "the gym goal"?** The Gym Habit is mon/wed/fri (3 per week). "Days
  left" could mean days left this week vs sessions still needed (the
  arithmetic that actually makes urgency honest: 2 sessions needed, 2 days
  left = no slack), or a dated fitness **Goal**. Decide which number.
- **Eating right** is the calorie Cap Allowance; LVTM-0019 "a Goal absorbs
  what serves it" may be the bridge (link the Cap to the fitness Goal).

## Next step

Run the `grilling` / `grill-with-docs` skill with the user on the questions
above, then spec. Do not add a push kind or a red token before that.
