# 92 — Dave's Killer Bread, from the label

Status: **shipped**
Asked for by: the user, 2026-09-19

> *"I eat Dave's multigrain bread, which is somewhat more heavy. I think
> we need to log in a specific Dave's multigrain bread's calories so that
> we are more accurate."*

Follows [91](./91-bug-a-portion-that-was-a-count-not-a-serving.md), which
flagged the generic row as suspicious but deliberately left the number
alone pending the label.

## ⚠️ I had the correction backwards

91 reasoned that the stored figure was *too high*:

```
stored: 1 slice (28g) =  80 cal, 4 g   ->  2.86 cal/g
        multigrain runs 2.4-2.7 cal/g  ->  "a 28g slice is nearer 67-76"
```

The density reasoning was right. The **slice weight was not**, and it was
the load-bearing half:

```
label:  1 slice (45g) = 110 cal, 6 g   ->  2.44 cal/g
```

So the density estimate was too high *and* the slice was far too small,
and the two errors pointed in opposite directions. My suggested fix
(`--cal 70`) would have moved 3 slices from 240 to 210 when the truth is
**330** — further from the answer than the number I was correcting.

⚠️ The lesson is narrow and worth keeping: when an estimate has two
factors, checking one and trusting the other is not a check. A *density*
that looks plausible says nothing about the *size* it is multiplied by,
and for a branded product the label settles both at once — as it did for
the cookies in 81.

## What changed

```
#36  Dave's Killer Bread Whole Grains & Seeds
     "1 slice (45g), per label"   110 cal · 6 g
     aliases: daves killer bread, dave's killer bread, killer bread,
              daves bread, multigrain bread, whole grains and seeds
```

⚠️ The generic `#14 multigrain bread` is **retired**, not left beside it.
Two live rows both answering to "multigrain bread" would hit ticket 61's
ambiguity guard and turn every bread log into a question — and the user
eats this bread, so the plain phrase should resolve to it. Verified:
`multigrain bread`, `daves killer bread` and `killer bread` all resolve
to `#36`.

⚠️ `per label` is in the portion text on purpose. Ticket 82 established
that a portion must state what its numbers rest on; "measured from the
packet" is the strongest such statement there is, and it tells a future
reader not to re-estimate it.

## Live data

Entries 458/459 voided, re-logged through the real bot path:

```
3 slices   240 cal · 12 g   ->   330 cal · 18 g
```

Today now reads **956 cal / 70 g**, with every row resolving from the
food table and no lookup call.

- 3112 Python tests pass, ruff clean. No code changed — this is a data
  correction and the guard that made it safe already shipped in 91.
