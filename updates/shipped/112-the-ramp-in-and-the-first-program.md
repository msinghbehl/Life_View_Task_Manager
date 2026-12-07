# 112 — The ramp-in and the first Program

Status: ✅ **SHIPPED 2026-10-03** — `aa52545` `b8a90e1`

> The equipment inventory and the seeded Program. ⚠️ **This ticket's own acceptance criterion was wrong and was corrected**: demanding MEV produced a 13-exercise, 80–115 minute beginner session and made the band generate the Program. Now MV with a session-length ceiling.
>
> Part of the strength-training build; the full commit table and the
> live state are in [TRAINING-BUILD.md](../shipped/TRAINING-BUILD.md).

Original status below.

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

## ⚠️ Pre-verified against the live library, 2026-10-01 — read before coding

The orchestrator ran the table above against the 584 seeded exercises. **Two
findings change what this ticket must do.**

### 1. Name matching is not just lossy, it picks the WRONG movement

Four of the 26 names resolve to nothing (`hip thrust`, `machine chest press`,
`machine shoulder press`, `chest-supported row`). Worse, several that *do*
match resolve to something else entirely:

```
"leg press"          -> Calf Press On The Leg Press Machine   (a CALF exercise in a squat slot)
"overhead extension" -> Kettlebell Halo with Overhead Extension (not a triceps movement)
"hack squat"         -> Barbell Hack Squat                    (barbell, which is off by default)
"dumbbell bench"     -> Decline Dumbbell Bench Press          (decline, not flat)
"standing calf raise"-> Rocking Standing Calf Raise           (barbell)
```

**Therefore the seed must name exact `slug`s, never a substring.** These 27
are verified present, with the correct primary muscle and no barbell:

| pattern | A | B | C |
|---|---|---|---|
| squat | `Goblet_Squat` | `Leg_Press` | `Hack_Squat` |
| hinge | `Lying_Leg_Curls` | `Butt_Lift_Bridge` | `Seated_Leg_Curl` |
| h.push | `Dumbbell_Bench_Press` | `Machine_Bench_Press` | `Pushups` |
| v.push | `Arnold_Dumbbell_Press` | `Cable_Shoulder_Press` | `Side_Lateral_Raise` |
| h.pull | `Seated_Cable_Rows` | `Bent_Over_Two-Dumbbell_Row` | `Lying_T-Bar_Row` |
| v.pull | `Close-Grip_Front_Lat_Pulldown` | `Pullups` | `Rope_Straight-Arm_Pulldown` |
| triceps | `Triceps_Pushdown` | `Tricep_Dumbbell_Kickback` | `Machine_Triceps_Extension` |
| biceps | `Dumbbell_Bicep_Curl` | `Alternate_Hammer_Curl` | `High_Cable_Curls` |
| calves/core | `Standing_Calf_Raises` | `Plank` | `Seated_Calf_Raise` |

### 2. That template FAILS this ticket's own MEV test — do not just seed it

Audited at 3 sets per compound, 2 per isolation, each Card once a week
(`n_per_week = 3`), counting secondaries at 0.5 per LVTM-0035:

```
shoulders  19.5  in band        quadriceps   9.0  BELOW MEV
triceps    13.5  in band        chest        9.0  BELOW MEV
biceps     13.5  in band        glutes       7.5  BELOW MEV
lats       13.5  in band        abdominals   3.0  BELOW MV
hamstrings 12.0  in band        forearms     2.0  BELOW MV
middle back 12.0 in band
calves     10.5  in band
```

So the obvious-looking template leaves **chest and quads under-trained** —
exactly the failure the user asked this feature to prevent ("ensure that all
parts of my body get proper attention"). Tune it until the audit passes, and
let the audit be the test rather than eyeballing the table. Note `shoulders`
at 19.5 is already near the MAV ceiling because every press counts them
secondary, so adding press volume is not the lever; add **direct** quad and
chest work.

### 3. ⚠️ This refines LVTM-0035: the band cannot be uniform across all 17 muscles

`forearms` at 2.0 and `abdominals` at 3.0 are not defects, and no sane program
puts 10 direct weekly sets into forearms.
[LVTM-0035](../../docs/adr/0035-the-volume-band-audits-the-program-it-never-generates-it.md)
says "one seeded default band per muscle group, editable" — **running the
numbers shows one band for all 17 dataset muscles is wrong**, because the
dataset's muscle list includes support muscles (`forearms`, `neck`, `traps`,
`lower back`, `abductors`, `adductors`) that are trained indirectly by design.

**Decision for 110/112:** the band applies to a named set of **primary
trained** groups — chest, back (lats + middle back), shoulders, biceps,
triceps, quads, hamstrings, glutes, calves, abs. Support muscles are still
**reported** (so nothing is hidden) but carry no band and never read "BELOW
MV", which would be a permanent false alarm. Record this in 110's
implementation and amend LVTM-0035's "one band" sentence when 110 lands.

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
