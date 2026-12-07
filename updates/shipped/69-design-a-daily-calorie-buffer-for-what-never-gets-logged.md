# 69 — Design: a daily calorie buffer for what never gets logged

Status: ✅ **SHIPPED 2026-10-03** — `292fb51`

> The buffer COUNTS. ⚠️ **Fired on the live database 2026-10-03**: Calories (allowance 1) carries a 150-calorie buffer effective **2026-10-04**, at the next boundary so days already eaten are not re-judged. Verified: 10-02 and 10-03 resolve buffer 0 and are untouched; 10-04 onward reads 2350 remaining on an empty day.
>
> Part of the strength-training build; the full commit table and the
> live state are in [TRAINING-BUILD.md](../shipped/TRAINING-BUILD.md).

Original status below.

Status: **DECIDED 2026-09-29 — ready-for-agent.** The user chose **C, counting**:
the buffer counts toward the verdict, not merely toward the drawing.

> **Q1 (the only load-bearing one) — the buffer COUNTS.** The verdict becomes
> `logged + buffer ≤ bound`, so invisible cooking oil can genuinely breach the
> Cap, which is what was asked for. ⚠️ **The closed-period fold therefore reads
> it, so [LVTM-0024](../../docs/adr/0024-anything-the-closed-period-fold-reads-is-versioned.md)
> forces a versioned side-table `allowance_buffer_version`** — same shape as
> `allowance_bound_version`, with `effective_from` at the next boundary and
> look-up **as-of-the-date**. A plain column on `allowance` would silently
> rewrite every past day's Mark and XP the first time the buffer is retuned.
> ⚠️ `core.versions.resolve_as_of` breaks a same-`effective_from` tie toward the
> row supplied **last**; the caller's own `ORDER BY effective_from, id` is what
> makes that mean "most recently written".
>
> **Q2 — per-Allowance**, set on Calories alone. Not global.
>
> **Q3 — `cap` only.** A buffer on a `floor` means "credit me protein I did not
> log", which pays you for not logging — refuse it outright at the write
> boundary rather than leaving it configurable. This is 09 D8's honest-logging
> argument, and it is the same refusal LVTM-0034 makes for an unopened Session.
>
> **Q4 — default 150, and it stays a guess until 113 can estimate it.** The gap
> between the weight trend and logged intake estimates the buffer, so
> [113](./113-the-block-review.md) may *propose* a revision behind its ✅ gate;
> it may never write one.
>
> Build position: **after 109, before 113** — the user asked for it explicitly
> there, and 113's prompt is wrong without it.
Raised by: the user, 2026-09-12
Wanted from: **week of 2026-09-20** (the user's own start date)

> *"I am thinking about adding a buffer to calories each day starting
> probably from week of 20th Sept, since I think there might be small
> things like oil, sauce, cream, etc. which might not be getting captured
> cleanly and for my fitness journey it will be useful to have that
> buffer."*

## The problem is real and it is structural

The Calories Cap is a **fold over logged Entries**
([LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md)). It is
therefore exactly as complete as the logging is — and cooking fat, oil,
sauce, dressing, cream in coffee and the butter a restaurant finished the
dish with are **systematically** under-logged, never randomly. Nobody
texts the bot "1 tbsp olive oil".

That means the gauge does not have noise, it has a **bias in one
direction**. Today's numbers make the size of it plausible:

```
Calories  cap   2500/day   effective 2026-09-07
Protein   floor  150/day   effective 2026-09-07
```

A 100–200 cal/day invisible shortfall is 4–8% of the Cap, and against a
15 lb goal it is roughly the entire weekly deficit. So this is not a
cosmetic ask.

⚠️ Note the bias is **asymmetric across the two gauges**: unlogged oil
inflates real calories (making a `cap` look met when it was breached),
but unlogged trace protein is negligible, so the `floor` is roughly
honest. A buffer that applied uniformly to both would be wrong.

## Three candidate shapes, and why the choice is not obvious

### A. Just tighten the bound — no code at all

Append one row and stop:

```sql
INSERT INTO allowance_bound_version (allowance_id, amount, effective_from)
VALUES (1, 2350, '2026-09-20');
```

This already works, needs nothing built, and lands correctly at a future
boundary — which is exactly what the rules require anyway (*a change
lands at the next boundary*, and the user picked a future Monday
unprompted).

**Why it is still unsatisfying:** it makes the system state something
false. The target is 2500 with a 150 allowance for the invisible; the
bound now says the target is 2350. The *reason* lives nowhere — not in
the gauge, not in the history, only in memory. In six weeks "why is my
Cap 2350?" has no answer the app can give, and the temptation is then to
edit it back and lose the buffer silently.

### B. An automatic daily Entry for the untracked

Write ~150 cal/day as a real Entry labelled "untracked cooking fat".

**Refuse this.** An Entry is the record of something that happened. This
one did not happen in any specific way, and it would then be folded by
everything downstream — `Remaining`, the Breach verdict, the heatmap
Mark, the XP — as though it were observed. It also lands in the
`Nutrition Logged Today` list (ticket 62), which is explicitly "only
foods with calories and protein", next to real food the user actually
ate. Fabricating log rows to correct for missing log rows is the one
approach that makes the log itself untrustworthy.

### C. A first-class `buffer` on the Allowance

The honest version: the Cap stays 2500, a buffer of 150 is recorded
alongside it, and the gauge draws it — a band before the bound, so the
user can see both *what I logged* and *what I am assuming I missed*.

⚠️ **This is where the design question actually bites.** Apply
[LVTM-0024](../../docs/adr/0024-anything-the-closed-period-fold-reads-is-versioned.md)'s
test: *is the field read by `mark(day) = satisfied ÷ required`?*

- If the buffer only **draws** — the verdict is still logged-vs-2500 —
  then it is presentation, it may be a plain column, and it is nearly
  free. But then it changes no outcome, and the user's actual goal
  (don't let invisible calories quietly break the Cap) is unmet.
- If the buffer **counts** — the verdict becomes `logged + 150 ≤ 2500` —
  then the fold reads it, and it is **not a column on `allowance`**. It
  needs a version side-table (`allowance_buffer_version`), the same
  shape as `allowance_bound_version`, or retuning the buffer next month
  silently rewrites every past day's Mark and XP.

The second is almost certainly what is wanted, and it is the one with
real cost. **That is the decision this ticket exists to force**, and it
should be made before any code is written, because getting it wrong is
the kind of mistake that is invisible until a month of history has
already been rewritten.

## What is genuinely undecided

1. **Does the buffer count toward the verdict, or only draw?** (Above.
   Everything else follows from this.)
2. **Per-Allowance, or global?** It plainly belongs on Calories. It
   plainly does not belong on Protein, Caffeine or Dining Out. So it is a
   per-Allowance field that will be set on exactly one Allowance — which
   is weak evidence it is really a *property of Calories* rather than a
   general feature.
3. **Is it a `cap`-only concept?** A buffer on a `floor` would mean
   "credit me protein I didn't log", which pays you for not logging.
   Likely refuse for `floor` outright rather than leave it configurable.
4. **The size.** 150 is a guess. It could be derived once there is
   enough data — see [70](./70-design-a-fitness-coach-over-food-weight-and-workouts.md),
   which is the surface that could actually estimate it from weight
   trend vs. logged intake instead of guessing.

## Recommendation if it has to ship on the 20th

Take **A** on the 20th (one SQL row, honest about being a stopgap, and
reversible), and treat **C** as the real ticket — because the thing that
makes C worth building is not the arithmetic, it's the gauge showing the
buffer *as a buffer*, and that needs the versioning question settled
first.
