# LVTM-0035 — The volume band audits the Program; it never generates it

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
