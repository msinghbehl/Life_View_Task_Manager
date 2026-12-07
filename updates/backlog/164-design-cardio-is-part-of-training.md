# 164 — Design: cardio is part of Training

Status: ready-for-human — design resolved 2026-12-06 (LVTM-0043); slices need specs
Batch: goal-shaping agent (LVTM-0042), prerequisite for its cardio lines

Decided 2026-12-06 in the goal-shaping agent grilling: cardio becomes part of
**Training**, not a Habit or a Measured Goal beside it. Driver: Goals like a
visible-abs physique need cardio and core work inside the same Program, and
the agent must be able to build strength, cardio or hybrid Programs by
interview.

Today Training has no cardio at all: an **Exercise** is a movement with muscles
and an equipment class, a **Set** is load × reps with **RIR**, and Progression,
**Coverage**, **Gain** and **Stall** are strength folds. Core bodyweight work has
already shipped — [144](../shipped/144-bodyweight-is-a-load-not-an-unknown.md)
(bodyweight is a load) and [155](../shipped/155-timed-holds-count-seconds.md)
(timed holds count seconds) — so this ticket is about cardio proper.

## Resolved in the 2026-12-06 grilling ([LVTM-0043](../../docs/adr/0043-cardio-is-a-bout-folded-like-a-set.md))

1. The unit is a **Bout**: duration (required), distance (optional), **Zone**,
   optional average heart rate — its own row, never a Set. A cardio Slot
   prescribes a duration range and a Zone. Intervals are one Bout at the hard
   Zone, structure in the Slot's notes.
2. Bouts are **typed in** from the watch; Apple Health import is a later
   ticket (the hard part is matching a workout to a Slot; first check which
   workout fields an iOS Shortcut can read).
3. **Zone** 1–5 is the watch's, a self-report like RIR; never computed here.
4. Exercises get a stored **kind**; cardio = the dataset's 14 cardio rows plus
   **user-added** cardio Exercises (name + equipment class). Muscles of a cardio
   Exercise are never read.
5. **Double progression on duration** within the Zone, default +5 min
   increment, overridable; interval Slots increment 0.
6. **Gain**: vs the 3-week best Bout — Zone ≤ bar's, duration ≥ bar's, and
   longer or farther. **Stall** reported for cardio, never a deload candidate;
   the 2-week Gain standard and the strength Checkpoint read strength only.
7. **Coverage** gains one cardio row: weekly minutes, Zones 4–5 ×2, band
   150–300 (WHO), editable, source printed.
8. **Standalone Bouts** (no Session) count toward Coverage and Gains, carry no
   progression, never move the ring, and **never complete the gym Habit**.
9. **Completeness**: a cardio Slot is one unit, `min(1, minutes ÷ range bottom)`.

## Slices (each its own ticket when started)

1. **Schema + kind** ([175](../in-progress/175-cardio-schema.md)) — `exercise.kind`, import the 14 cardio rows, user-added
   cardio Exercises, cardio Slots (duration range, Zone, increment), `bout`
   table (Session-bound or standalone), void/correct like a Set.
2. **Logging** ([176](../in-progress/176-cardio-logging.md)) — the Bout sheet in a Session and standalone; finished-Session
   and next-Session preview wording.
3. **Folds** ([177](../in-progress/177-cardio-progression-and-completeness.md) + [178](../in-progress/178-cardio-gain-stall-coverage.md)) — next range, Gain, Stall, cardio Coverage row, Completeness unit;
   property checks extending `formal-verify-progression`.
4. **Agent lines** ([179](../in-progress/179-cardio-lines.md)) — cardio Slots and Exercises as Change set lines (165).
5. **Apple Health import** — later; own design.

## Still open

- Does a cardio Habit get ticked automatically by any Bout, or by hand?
- Units for distance (km / mi) — a display setting, or per Bout?

## Original questions (all answered above)

- What a cardio **Set** records: duration, distance, pace, heart-rate zone,
  intervals — which are required, which optional?
- Where cardio Exercises come from: `free-exercise-db` has a `cardio` category;
  is it enough, or are runs/rides/rows modality + effort rather than exercises?
- Is there a cardio progression fold, and what does it fold (weekly minutes,
  pace at a distance, zone-2 time)? LVTM-0033's rule — Python computes, the
  model never sets a number — should hold here as it does for loads.
- Does **Coverage** gain a non-muscle axis (weekly cardio minutes in a band)?
- What do **Gain** and **Stall** mean for a cardio Slot, if anything?
- Does a hybrid **Card** mix strength and cardio Slots, or does a Program
  alternate strength and cardio Cards?
