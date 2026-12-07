# 164 — Design: cardio is part of Training

Status: needs-triage — design ticket, wants its own grilling session
Batch: goal-shaping agent (LVTM-0042), prerequisite for its cardio lines

Decided 2026-12-06 in the goal-shaping agent grilling: cardio becomes part of
**Training**, not a Habit or a Measured Goal beside it. Driver: Goals like a
visible-abs physique need cardio and core work inside the same Program, and
the agent must be able to build strength, cardio or hybrid Programs by
interview.

Today Training has no cardio at all: an **Exercise** is a movement with muscles
and an equipment class, a **Set** is load × reps with **RIR**, and Progression,
**Coverage**, **Gain** and **Stall** are strength folds. Core bodyweight work is
already in flight — [144](../in-progress/144-bodyweight-is-a-load-not-an-unknown.md)
(bodyweight is a load) and [155](../in-progress/155-timed-holds-count-seconds.md)
(timed holds count seconds) — so this ticket is about cardio proper.

## Open questions for the grilling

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
