# 110 — Coverage, audited

Status: ✅ **SHIPPED 2026-10-03** — `b8a90e1`

> Weekly sets per muscle as a fold, audited against a band. ⚠️ **LVTM-0035 amended twice** with the code: support muscles are reported but unbanded, and MEV is a target to grow into rather than a gate.
>
> Part of the strength-training build; the full commit table and the
> live state are in [TRAINING-BUILD.md](../shipped/TRAINING-BUILD.md).

Original status below.

Status: **ready-for-agent** — designed 2026-09-27
Settles: [LVTM-0035](../../docs/adr/0035-the-volume-band-audits-the-program-it-never-generates-it.md)
Depends on: **107**

The user's *"ensure that all parts of my body get proper attention"*, built as a
**check on the Program you own** rather than a solver that writes one.

## The fold

```
coverage(week) = over finished Sessions' logged sets in the window,
                 grouped by the exercise's muscles:
                     primary   -> 1.0
                     secondary -> 0.5        <-- a declaration, not a measurement

reported per muscle against that muscle's band:
    below MV      "nothing in the Program trains these"
    MV..MEV       "maintaining, not growing"
    MEV..MAV      in band
    above MAV     "above the productive range"
```

Seeded default band, **one for all muscles**, editable per muscle:
`MV 6 / MEV 10 / MAV 20` weekly sets.

⚠️ **Do not invent per-muscle MEV tables.** RP publishes only **MV ≈ 6**
publicly and points at paid per-muscle guides, so eleven muscle-specific numbers
would be exactly the confident-sounding fabrication this feature exists not to
produce. One band, seeded, editable, with its provenance printed beside it in
the UI.

⚠️ **Frequency is not a term in this.** Schoenfeld's 2016 meta-analysis found
2×/week beat 1×/week and is still widely quoted; the
[2019 update over 25 volume-equated trials found no independent frequency
effect](https://pubmed.ncbi.nlm.nih.gov/30558493/). "Did I hit chest twice this
week" is a question this system deliberately does not ask.

## Where it renders

**The Fitness Area page**, as a review panel — that is what an Area page is for
([LVTM-0017](../../docs/adr/0017-every-area-page-is-the-generic-layout.md)), and
it stays generic: the panel renders **iff the Area has an active Program**,
exactly as a Goal block renders iff there is a Goal. No bespoke Area page, no
seventh hand-written layout.

Also a compact form at the foot of `/train`, at `window=7d`.

⚠️ A **different time horizon is a different `window`, never a different
widget** ([LVTM-0018](../../docs/adr/0018-the-window-is-the-mode-switch.md)).
The same panel serves `7d` and `30d`; do not build a second one.

⚠️ `0.5` for secondaries must be **stated on screen** wherever the number
appears. An unlabelled convention presented as a measurement is the same class
of dishonesty as an unlabelled estimate.

## What it may do, and may not

- **May**: report a shortfall, and offer the swap that would close it — *"swap
  core → standing calf raise?"*, chosen from Exercises whose primary muscle is
  the short one and whose equipment is available.
- **May not**: apply that swap, generate a Card, or reorder a Program. The offer
  is a link into the Program form; the user applies it.

## No data gate

Unlike ticket 70's prose coach, coverage needs **no threshold**. One Session in,
it correctly reports *"chest 3 sets, everything else 0"* — true and useful.
The gate exists for inference; counting needs no gate.

## Tests

1. **A primary counts 1.0, a secondary 0.5.** One exercise, both roles asserted.
2. **An exercise with three secondaries contributes 1.5 across them**, not 3.0
   and not 0.
3. **A muscle no Slot trains reads 0 and 'below MV'**, not absent from the list.
   *This is the whole point of the feature; a missing row helps nobody.*
4. **Voided sets do not count.** *Mutant: read the base table instead of
   `_live`.*
5. **An unfinished Session does not count** toward the week.
6. **The band is editable and the fold reads the edit** — and ⚠️ the band is
   **not versioned**: apply LVTM-0024's test, `mark(day)` does not read it, so
   it is a plain column. Assert no version side-table is added.
7. **`window=7d` and `window=30d` come from one code path**, asserted by
   parameterising one test.
8. **The swap suggestion never writes.** Assert the endpoint is a GET and that
   no Program row changes when it is called.
9. **The suggestion respects the equipment inventory** — an exercise whose class
   is marked unavailable is never offered (ticket 112).
