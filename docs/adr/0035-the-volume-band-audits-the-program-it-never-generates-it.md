# LVTM-0035 — The volume band audits the Program; it never generates it

> ⚠️ **Amended 2026-12-06 by [LVTM-0042](./0042-the-agent-proposes-only-the-app-applies.md):** the goal-shaping agent may build a new Program or edit one — by interview, every exercise your choice, behind the Change set gate with its Coverage shown as an impact. Nothing generates a Program unasked, and the band still audits rather than solves.

Decided 2026-09-27 in
[110 — Coverage, audited](../../updates/backlog/110-coverage-audited.md).
Answers the user's *"ensure that all parts of my body get proper attention"* and
records why that did not become a solver.

**Weekly sets per muscle group is computed as a fold and shown against a band.
Nothing selects exercises for you: the band is a check on a Program you own, not
an oracle that writes one. A muscle below its band is reported, with the swap
that would fix it offered — never applied.**

```
coverage(week) = fold over logged sets, grouped by the exercise's muscles
                 primary muscle  -> 1.0 set
                 secondary       -> 0.5 set        (stated, not derived)

  chest     9.0   band 10-20   1 short
  lats     12.0   band 10-20   in band
  calves    0.0   below MV 6   nothing in the Program trains these
```

## Why a generator was refused

A solver over `free-exercise-db`'s 876 rows is genuinely buildable: every row
carries `primaryMuscles`, `secondaryMuscles`, `equipment`, `force`, `mechanic`
and `level`, which is enough to fill movement-pattern slots subject to a
per-muscle set budget. It was refused for two reasons.

**The dataset is not a program library.** Of 876 rows, 584 are `strength`; the
rest are stretching, plyometrics, strongman and olympic lifts. A solver
optimising a set budget will reach for a `strongman` row that satisfies the
constraint and belongs nowhere near a beginner's third gym session.

**More importantly, it is the failure ticket 70 was written to avoid, one layer
up.** That ticket's whole argument for a data gate is that *"a coach that says
'not enough data yet, 9 of 21 weigh-ins' is trustworthy; one that guesses is
not."* A generated Program is a guess with a barbell attached, and it arrives on
day one when there is no data at all. The audit inverts the relationship: the
science does not tell you what to do, it tells you **what your own Program is
missing**, and it can only say that once there are logged sets to count.

## Why the band is a band, and where its numbers come from

The landmarks come from Renaissance Periodization's framework — **MV ≈ 6**
sets/week to maintain, **MEV** the lowest volume that grows, **MAV ≈ 12–20** the
productive range, **MRV** the recoverable ceiling. ⚠️ **Per-muscle tables were
deliberately not invented.** RP's public article gives only the MV figure and
points at paid per-muscle guides, so a hardcoded table of eleven muscle-specific
MEVs would be exactly the confident-sounding fabrication this feature is meant
not to produce. One seeded default band per muscle group, editable, with its
provenance printed next to it.

**Frequency is not in the band at all.** Schoenfeld's 2016 meta-analysis found
2×/week beat 1×/week, and is still widely quoted; his
[2019 update over 25 volume-equated trials found no independent frequency
effect](https://pubmed.ncbi.nlm.nih.gov/30558493/). So "did I hit chest twice
this week" is not a question this system asks, and
[LVTM-0032](./0032-a-session-freezes-the-next-card-in-the-rotation.md)'s ring —
which cannot answer it — costs nothing by being unable to.

## Secondary muscles count half, by declaration

A row's `secondaryMuscles` contribute 0.5 of a set. This is a **convention, not
a measurement**, and the UI must say so wherever the number appears. The
alternatives were worse: counting secondaries in full makes every press a chest
*and* triceps *and* shoulder set and inflates every muscle past its band, while
counting them at zero says a close-grip bench trains no triceps. Half is the
common practice and it is honest as long as it is labelled.

## Consequence: the audit is a fold, so it needs no gate

Unlike ticket 70's prose coach, coverage has **no data threshold to clear**. It
reports what is in the log — one session in, and it correctly says *"chest 3
sets, everything else 0"*, which is true and useful rather than a guess. The
gate exists for inference; counting needs no gate.

## Amendment, 2026-10-01 — the band does not apply to every muscle group

Ticket 112a's pre-verification of the seeded Program found six of the
dataset's 17 muscles — `forearms`, `neck`, `traps`, `lower back`,
`abductors`, `adductors` — are trained only **indirectly**, as a side
effect of compound lifts aimed at a different muscle, never by design.
Banding them the same way as the 11 primary groups above makes
`forearms 2.0` read **"BELOW MV"** forever: a permanent false alarm no
amount of real training ever clears, because nothing in a sane Program
puts 6+ weekly sets of *direct* forearm work next to squats and presses.

This refines, rather than reverses, this ADR's "one seeded default band
per muscle group" sentence: the seeded band (`MV 6 / MEV 10 / MAV 20`)
still applies uniformly, but only to `BANDED_MUSCLES` — chest, lats,
middle back, shoulders, biceps, triceps, quadriceps, hamstrings, glutes,
calves, abdominals. The other six are still **reported** (ticket 110's
`weekly_coverage`/`logged_coverage` both return every muscle a Program
or a logged Session actually touches, never only the banded ones — "a
missing row helps nobody" applies here too) but carry a third
`"unbanded"` status that is never scored below/above anything. A support
muscle is exactly as visible as a primary one; it is simply never told
it has failed a target it was never trying to hit.

## Amendment, 2026-10-01 — MEV is a target to grow into, not a gate

Ticket 112's own first tuning pass demanded every banded muscle clear
**MEV**, not MV, on the seeded Program. That criterion was wrong on its
own terms: tuning to it produced a 13-exercise, 35-set, 80–115 minute
beginner session — roughly double the Fundamentals template this feature
cites as its model — for two reasons that matter more than the number.
It made the band **generate** the Program rather than audit it, exactly
what this ADR's main argument forbids; and MEV is the lowest volume that
grows a *developed* trainee, so holding a beginner's first Program to it
optimised the metric against the thing the metric is for. The seed owes
only: nothing at zero, nothing below MV, and a session someone will
actually finish (`tests/test_coverage.py`'s own corrected regression
class documents this in full).

Ticket 110's audit reflects the same correction in its own reporting:
a banded muscle sitting between MV and MEV reads **"maintaining, not
growing"**, a legitimate state, never a shortfall — four states in total
(below MV / maintaining / in band / above MAV), widened from this ADR's
original three-state sketch at the top of this file.
