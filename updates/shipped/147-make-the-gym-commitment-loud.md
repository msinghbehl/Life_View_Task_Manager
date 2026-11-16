# 147 — Make the gym commitment loud: days left, every morning and on screen

Status: shipped 2026-11-16 as 147a–147d (see the split below); awaiting the user's merge and ship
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

---

# Grilling outcome — 2026-11-14 (user + orchestrator)

Live facts first (read-only): Gym is **3 per week, any days**, Mon–Sun
anchored weeks (not mon/wed/fri as written above). Four weeks with no session
(2026-10-12 to 11-08), no pause recorded. Gym served the physique Goal
(open-ended); the weight-loss Goal (dated 2026-12-07, 215.0 → 200.0, at 209.2) served
only a weigh-in Habit.

## Decisions

1. **The number is a dated Goal's countdown**, not the weekly session math
   (that stays as a line).
2. **The physique Goal gets a deadline: 2027-04-30**, run from 2026-12-01 as
   five monthly **Checkpoints** ending Dec 31, Jan 31, Feb 28, Mar 31,
   Apr 30. The weight-loss Goal stays as it is (Dec 7), answered on its own.
3. **A Checkpoint serves the physique Goal**, one level deep (LVTM-0038), and
   renders inside it.
4. **Weight targets:** the user gives the Apr 30 weight; the form splits it
   evenly from Dec 1, every month editable before saving.
5. **Strength is read from the gym log**, never typed as Readings.
6. **Strength Checkpoint = the rule and the numbers:** met when no exercise
   went a 2-week window without a **Gain**; each lift also shows its next
   Gain as concrete numbers (the weight × reps that would count).
7. **Gain** (LVTM-0039): beats the exercise's best set of the last 3 weeks;
   at least as heavy, 3+ reps, higher estimated 1-rep max; bodyweight = reps,
   holds = seconds. User rejected a 3-week moving average (after the
   drawbacks), a flat rep floor and "≤2 reps lost".
8. **Stall** becomes two consecutive Sessions with no Gain (LVTM-0039).
9. **The Countdown is a fourth push kind** (LVTM-0037), 06:00–07:00, alone.
   The user chose this over a Check-in line and over the Check-in's first
   bubble.
10. **Red only on a real miss:** 🟢 on pace, 🟠 at risk (behind weight pace,
    no slack in the gym week, a lift's 2-week window closing), 🔴 missed (the
    gym week can no longer be met, a lift past 2 weeks without a Gain, a
    Checkpoint passed un-met). Days-left is always big and bold.
11. **Today:** a Checkpoint block at the top that absorbs Gym, Calories and
    Protein (they leave their usual Today spots, LVTM-0019 per surface).
12. **Eating** is its own line with its own colour (yesterday's breach red on
    that line); it does not repaint the headline.
13. **A "Count down every morning" switch on Dated Goals** (web form). The
    Countdown follows the soonest-due switched-on Goal, leading with its
    current Checkpoint: the weight-loss Goal now, the Dec Checkpoint after Dec 7.

## Proposed split (specs to write, in this order)

- **147a Gain and Stall** ([shipped](../shipped/147a-gain-and-stall.md)): the fold, "next Gain" numbers, Stall/deload
  rewired, formal property checks. No UI beyond what exists.
- **147b Checkpoints** ([shipped](../shipped/147b-checkpoints-and-the-plan.md)): Goal → Goal (one level), the dated physique Goal with the
  even-split weight form, strength Checkpoints reading 147a, the
  absorbing render on the Goal block.
- **147c Today's Countdown block and the Goal switch** ([shipped](../shipped/147c-the-countdown-on-today.md)) (needs a, b; the
  switch moved here from 147d because the block needs it too).
- **147d The Countdown push** ([shipped](../shipped/147d-the-countdown-push.md)) (needs a, b, c; reads c's fold).
