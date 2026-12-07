# 70 — Design: a fitness coach over food, weight and workouts

Status: ✅ **SHIPPED 2026-10-03** — `8d31840` `a7907b3`

> ⚠️ **Now fully resolved.** The workout half shipped as 113, and 113's prompt also carries the food and weight series — average logged calories with ticket 69's buffer named as a lower bound, plus the weight trend. The coach this ticket asked for exists; it refuses until its data gate is met.
>
> Part of the strength-training build; the full commit table and the
> live state are in [TRAINING-BUILD.md](../shipped/TRAINING-BUILD.md).

Original status below.

Status: **PARTLY RESOLVED 2026-09-27**. The workout half is designed and
carved out into [113 — The block review](./113-the-block-review.md); the
food/weight half stays here, still gated on data.

> Answers from the 2026-09-27 grilling: **cadence** at a Block boundary, not a
> fixed interval (113); **advice or observation** observation, with the one
> number the user acts on coming from a fold rather than the model
> ([LVTM-0033](../../docs/adr/0033-progression-is-a-fold-not-a-coach.md));
> **may it propose writes** yes, as a whole-Program diff behind a ✅ gate in a
> form, never a chat turn; **where the archive lives** `Growth`'s coaching
> archive, so prose does not split across two surfaces.
>
> ⚠️ **The gate is still unmet, and the ticket's own numbers now have a
> measurement.** As of 2026-09-27 the live database holds **16 weight readings
> over 17 days** (2026-09-11 → 2026-09-27) against a gate of ≥ 21 over ≥ 28
> days. 113 adds a third series with its own threshold — ≥ 8 finished Sessions
> across ≥ 3 weeks — and requires the refusal to name which series is short.

Original status: needs-decision — documented only, deliberately not implemented
Raised by: the user, 2026-09-12
Wanted from: **~one month out**, once there is data (user's own estimate)

> *"I am also thinking about having a fitness coach, a specific agent
> that looks through all my foods logged and weight and helps with
> insights into if I should make changes. I think once we have more data,
> probably in a month, we can release that feature."*

Later in the same message, the scope widens:

> *"this fitness agent can go through my food, weight and workouts and
> help and provide direction."*

So the full input set is food + weight + workouts, where workouts are
[71](./71-design-ingesting-a-workout-log-the-user-keeps-elsewhere.md)
and do not exist yet.

## Waiting a month is the right call, and here is the actual reason

Not because a month is a nice round number — because **the weight series
is two points old**:

```
goal_reading -> Goal 3 "Reach target weight"   (2150 -> 2000, POUNDS)
  2026-09-11   217.0 lb
  2026-09-12   215.0 lb
```

Those two readings only exist because ticket 65 shipped yesterday; before
that, four days of weigh-in Habit completions had produced **zero**
numbers. A coach handed this series would be reading a 2 lb drop over one
day and calling it a trend — which is water weight, and it is exactly the
kind of confident-sounding wrong answer that makes someone stop trusting
the feature on day one.

**The gate is therefore a data threshold, not a date.** Something like:
*≥ 21 weight readings spanning ≥ 28 days, and ≥ 21 days where calories
were logged at all.* Ship it when that is true, refuse to generate when
it isn't, and say why. A coach that says "not enough data yet, 9 of 21
weigh-ins" is trustworthy; one that guesses is not.

## What already exists, and what it constrains

There is already exactly one LLM-generated, stored artifact in the whole
system:

```
core/coaching_note.py   — append-only per period_key, latest wins
core/coaching_regen_queue.py
coaching_note (id, period_key, body, created_at)
```

Its docstring is worth re-reading before building this, because it states
the rule this feature inherits:

> *⚠️ This is deliberately the only stored-because-it-cannot-be-re-derived
> artifact in the whole economy.*

A fitness coach's output is the same kind of thing: prose, generated, not
foldable. So it should **reuse this table and its append-on-repair
discipline**, not invent a parallel store. A second `period_key`
namespace (`fitness-2026-10` alongside the existing monthly key) is
probably all that is needed at the storage layer.

⚠️ **This is a second LLM call site, and there are currently three.**
Classification (per message), the nutrition lookup (per unknown food,
ticket 68), and the monthly coaching note (09 D12, one call/month). A
fitness coach at monthly cadence is another ~1 call/month — negligible
against the stated ~$0.25–1/month budget, and unlike the classifier it is
a place where a stronger model genuinely earns its cost, the same
argument that justified `OPENROUTER_FOOD_MODEL`.

## The hard constraint: this cannot be a push

[LVTM-0015](../../docs/adr/0015-a-push-is-a-question.md): **a push is a
question; a fact is never pushed.** There are exactly three push kinds
and adding a fourth needs an argument against a stated number.

"Your protein averaged 118 g against a 150 floor while your weight
plateaued" is a **fact**. It is not answerable, so it cannot be a
Check-in line's job and it must not become a fourth push kind. It belongs
on a **surface**:

- inside the **Goal block** for `Reach target weight`
  ([LVTM-0019](../../docs/adr/0019-a-goal-absorbs-what-serves-it.md): a
  Goal absorbs what serves it — the weight chart is already there), or
- in **Growth**'s coaching archive, next to the existing monthly note.

The Goal block is the stronger answer: the insight is about that Goal,
the chart it reasons over is already rendered there, and 0019 says
anything serving a Goal renders inside it and nowhere else.

⚠️ The one thing that *could* legitimately be pushed is a **question** the
coach wants answered — *"protein has been under floor 12 of the last 14
days; drop the floor to 130, or keep pushing?"* That is answerable, and
it is a Check-in candidate rather than a new push kind. Worth designing
deliberately rather than letting insights drift into pushes.

## What it can actually reason over today

| Source | Status | Notes |
|---|---|---|
| Calories / Protein per day | ✅ real, since 2026-09-07 | `entry` folded per day; ⚠️ biased low, see [69](./69-design-a-daily-calorie-buffer-for-what-never-gets-logged.md) |
| Per-food breakdown | ✅ real | `nutrition_logged_on`, ticket 62 |
| Weight | ⚠️ 2 readings | series only starts 2026-09-11 |
| Gym / workout Habits | ✅ completions | *that* you trained, never *what* |
| Workout detail | ❌ | [71](./71-design-ingesting-a-workout-log-the-user-keeps-elsewhere.md) |

⚠️ **Feed it [69](./69-design-a-daily-calorie-buffer-for-what-never-gets-logged.md)'s
bias explicitly.** Logged calories are systematically *under* actual
intake. A coach that reasons "you ate 1900 and didn't lose weight,
therefore your maintenance is low" when the truth is you ate 2100 will
recommend cutting food that is already being under-eaten — an actively
harmful recommendation, from good data, for a structural reason. Either
the prompt is told the figure is a lower bound, or 69 lands first.

Inverting this is the interesting version: given weight trend and logged
intake over a month, **the gap between them estimates the buffer** — so
69 and 70 can settle each other rather than both guessing 150.

## What is undecided

1. **Cadence.** Monthly matches the existing note. Weekly is more useful
   for a cut and costs nothing extra. Daily is certainly wrong — it would
   read noise as signal, the exact failure the data gate exists to avoid.
2. **Is this advice or observation?** "Your protein averaged 118 g" is
   safe. "Eat 200 more calories" is a recommendation about the user's
   body from a model with no knowledge of their health. The tone
   boundary should be decided up front, not discovered.
3. **Does it get to propose writes?** Tempting — *"lower the Protein
   floor to 130?"* — and
   [LVTM-0029](../../docs/adr/0029-the-bot-may-create-a-commitment-behind-a-confirmation-gate.md)
   already provides the shape (proposed, written only on a ✅ that names
   every field). But 0029 permitted *creation*, deliberately not
   *editing*, and editing a bound retroactively touches versioned history.
   Default to read-only.
4. **Where the archive lives** if it's in the Goal block — the existing
   coaching archive is a Growth surface, and splitting prose across two
   places needs an answer.
