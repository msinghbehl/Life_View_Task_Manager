# LVTM-0043 — Cardio is a Bout, folded like a Set but never one

Decided 2026-12-06 in the grilling of
[164 — Cardio is part of Training](../../updates/backlog/164-design-cardio-is-part-of-training.md).
**Extends [LVTM-0033](./0033-progression-is-a-fold-not-a-coach.md),
[LVTM-0034](./0034-session-completeness-re-prices-the-habits-unit.md),
[LVTM-0035](./0035-the-volume-band-audits-the-program-it-never-generates-it.md) and
[LVTM-0039](./0039-a-gain-beats-the-three-week-best.md) to cardio.**

**Cardio joins Training as its own logged row, the Bout — duration (required),
distance (optional), the Zone your watch reported, and optionally an average
heart rate — against a cardio Slot that prescribes a duration range and a Zone.
Every rule that reads it is a Python fold mirroring its strength twin; the
model still never sets a number.**

```
Slot (cardio)   Zone 2, 25–35 min, increment +5 (0 for intervals)
Bout            32 min · 5.4 km · Zone 2 · [avg HR]          typed in, from the watch

next range      top reached at or below Zone  ->  range + increment     (0033's twin)
                above Zone                    ->  hold
Gain            vs best Bout in 3 weeks: Zone <= bar's, duration >= bar's,
                and longer or (both with distance) farther            (0039's twin)
Stall           reported; never a deload candidate (no load to lower)
Coverage        weekly minutes, Zones 4–5 x2, band 150–300 (WHO)     (0035's twin)
Completeness    cardio Slot = 1 unit, min(1, minutes / range bottom) (0034's twin)
```

## Why not seconds in `reps`, as ticket 155 did for planks

A plank is still sets of a hold, so 155 could store seconds in `reps` and
leave every fold alone. A 30-minute ride is not sets of anything: "1 set of
1,800" has nowhere to put distance or Zone, and every strength fold —
Coverage, the Gain estimate, Completeness — would misread it. A Bout is its own
row so that no strength fold can read it by accident.

## Why the Zone is the watch's, not computed

The user trains with an Apple Watch, which derives zones from a resting heart
rate it keeps updating. Computing Zones here from a stored max and resting
heart rate would be a second derivation, drifting from the first, and the two
would disagree about what Zone 2 was. An average heart rate also lies about
intervals. So the Zone is a self-report off the watch, trusted as RIR is.

## Why the stored `kind`, when 155 derived `timed`

155 derived "timed" from the dataset's `force = 'static'`. Cardio cannot be
derived: the dataset's 14 cardio rows lack an outdoor run and a swim, so cardio
Exercises can be **user-added**, and nothing in a row you added says what it
is. The kind is a column. Only cardio may be added; strength stays the curated
dataset, so 0035's strongman-row fear still holds. The dataset tags all 14 cardio
rows `quadriceps` (rowing included), so a cardio Exercise's muscles are never read.

## Standalone Bouts, and the gym Habit

A Bout may stand alone — a Saturday run is not the next Card in the ring
(LVTM-0032), and forcing it into a Session would consume Monday's Card. It counts
toward Coverage and Gains, carries no progression, and **never completes the
gym Habit**: a ten-minute walk must not keep a gym streak alive.

## Considered and refused

- **Intervals modelled per rep** — tapping mid-sprint for data no fold reads.
  One Bout at the hard Zone; structure in the Slot's notes.
- **Pace as the prescription** — half the modalities have no distance, and pace
  swings with terrain. Pace judges a Gain; it never prescribes.
- **Per-Zone Coverage bands** — no defensible published split; one WHO band.
- **Any Bout earns the whole Completeness unit** — fakeable in two minutes.
- **Apple Health import now** — the hard part is matching a workout to a Slot;
  deferred to its own ticket. Bouts are typed in.
