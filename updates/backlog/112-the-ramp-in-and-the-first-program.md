# 112 — The ramp-in and the first Program

Status: **ready-for-agent** — designed 2026-09-27
Depends on: **107**, and reads 110's audit

How training starts, for a user whose Gym Habit has 12 completions and no Set
log at all.

## The user's plan, and the one correction

> *"maybe a week or two I just do normal weight training of all my body parts and
> then we start off with understanding my current standing and then building off
> a plan from that"*

The instinct is right and the evidence supports both halves:

- **The first 2–4 weeks are largely neurological adaptation** — strength climbs
  fast (often 20–30%) through nerve-muscle coordination rather than growth, and
  the standard advice is to spend that window on light load and technique.
- **Full-body, 3×/week is the correct starting split**, not a PPL. It is
  [Nippard's own beginner recommendation (Fundamentals, full-body 3×/week)](https://www.jefit.com/routines/501422/jeff-nippards-fundamentals-full-body),
  and he says explicitly that his PPL program is *not* for beginners. It also
  happens to match the Gym Habit's existing `n_per_week = 3` exactly.

⚠️ **The correction: there is no "understanding my current standing" step to
build.** A working weight is found by picking a load you
[finish at RIR 2–3](https://pmc.ncbi.nlm.nih.gov/articles/PMC7927075/) — so two
weeks of load-finding **is** the baseline, arriving as a by-product of the Set
log. A separate assessment or 1RM test would add injury risk and reveal nothing
the log does not already hold. Do not build one.

## Ramp-in, as configuration and not as a mode

⚠️ **Do not add a `ramp_in` flag, a phase enum or a special Program state.** The
ramp-in is just a Program whose Slots start light, and the progression fold
(108) already handles it — a beginner's rapid early progress *is* double
progression firing every session. A mode would be a state machine to exit, a
branch in every fold, and a thing to explain.

What makes it a ramp-in is the seeded starting load: **`load = 0` meaning
"unknown"**, and the first Session's number pad opens empty with the cue *"pick
a weight you finish at 2–3 reps left"*. Once a Slot has one logged set it has a
load forever, and 108 takes over.

## The seeded Program

One Program, three Cards (`Full Body A / B / C`), built on movement patterns
rather than muscles so nothing is missed by construction:

| slot | A | B | C |
|---|---|---|---|
| squat | goblet squat | leg press | hack squat |
| hinge | romanian deadlift | hip thrust | back extension |
| horizontal push | dumbbell bench press | machine chest press | push-up |
| vertical push | seated dumbbell press | machine shoulder press | lateral raise |
| horizontal pull | seated cable row | dumbbell row | chest-supported row |
| vertical pull | lat pulldown | assisted pull-up | straight-arm pulldown |
| arms | dumbbell curl + triceps pushdown | hammer curl + overhead extension | cable curl + dip |
| calves / core | standing calf raise | plank | seated calf raise |

Targets: `3 × 8-10` on compounds, `2-3 × 10-15` on isolation — inside the
**6–30 rep** range that carries hypertrophy, where total volume matters more
than the specific range.

⚠️ **Every exercise above must resolve to a real `exercise.slug` at seed time,
and the seed must fail loudly if one does not.** A silently-dropped slot is a
muscle that quietly never gets trained — the exact failure this ticket exists to
prevent. Run 110's audit against the seeded Program **in a test** and assert
every muscle lands at or above MEV.

## The equipment inventory

The user does not know what the apartment gym has. So do not ask:

- Default the inventory to a typical apartment gym — `dumbbell`, `machine`,
  `cable`, `body only`, `other`. Leave `barbell` **off** by default (apartment
  gyms frequently have no rack), which is why Card A opens with a goblet squat
  rather than a back squat.
- Put **`⊘ not available here`** on every exercise on `/train`. One tap marks
  that equipment class unavailable and re-suggests the Slot from what remains.
- The inventory is discovered by use. No survey screen, no checklist to fill in
  standing in the gym.

⚠️ The inventory is a plain table read by 110's suggestion and by the Program
form. `mark(day)` never reads it, so LVTM-0024's test says it is **not**
versioned.

## Tests

1. **The seeded Program resolves every slug**, and a missing one fails the seed
   rather than dropping the slot.
2. **110's audit run over the seeded Program puts every muscle at or above
   MEV.** *The regression test for "all parts get proper attention".*
3. **`load = 0` renders as unknown, not as zero pounds**, and the pad opens
   empty with the RIR cue.
4. **A Slot with one logged set never returns to unknown.**
5. **No ramp-in flag exists.** Assert no phase/mode column on `program`.
6. **`barbell` is off by default**, and turning it on changes which exercises
   110 will suggest.
7. **Marking a class unavailable never deletes a logged Session's history** —
   frozen prescriptions still name the unavailable exercise.
