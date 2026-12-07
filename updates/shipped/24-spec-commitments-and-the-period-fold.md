# 24 — Spec: Commitments & the period fold

Status: ready-for-agent
Type: spec
Phase: 3 of 10 — ⚠️ the correctness heart of the system

Blocked by: [23 — Capture](./23-spec-capture-items-promote-unsorted.md)

Vocabulary: [CONTEXT.md](../../CONTEXT.md) → *Commitments*.
Governing ADRs: [LVTM-0004](../../docs/adr/0004-period-outcomes-not-a-merged-entity.md),
[LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md),
[LVTM-0008](../../docs/adr/0008-period-alignment-follows-reconciliation.md),
[LVTM-0024](../../docs/adr/0024-anything-the-closed-period-fold-reads-is-versioned.md),
[LVTM-0025](../../docs/adr/0025-a-correction-differs-a-backfill-completes.md),
[LVTM-0027](../../docs/adr/0027-high-water-marks-are-stored-folds-are-not.md).

## Problem Statement

Two commitments look alike and behave differently. A **Habit** is binary and
known done the moment you log it. An **Allowance** carries a magnitude and
stays *indeterminate until its period closes*, because the next **Entry** can
still blow it. Merging them into one entity carrying `direction × measure` was
tried while charting and refused — but they genuinely do share streaks,
shields and pauses, and writing that machinery twice guarantees the two
implementations drift.

Underneath sit three problems that only appear once real history exists:

- **Editing a commitment covers two opposite claims.** *From now on, 2100* must
  leave history untouched. *It was never 2400, I mistyped it* must re-fold it.
  Treating them as one operation makes whichever is default silently wrong half
  the time.
- **Some fields erase history rather than re-pricing it.** A `state` column on
  a Habit re-reads *today's* pause against *all* past periods, greying the
  whole heatmap backwards.
- **Logging late must not be taxed.** Recording yesterday's forgotten gym
  session should restore the streak, not cost a record you genuinely earned.

## Solution

Build **Habit** and **Allowance** as two entities sharing one mechanism: a
`met / failed / shielded / paused` **period outcome** sequence, over which
**Streak**, **Best**, **Shield** and **Pause** rules run exactly once
(LVTM-0004). Add the **Version** side-tables that make configuration
as-of-the-date, and the two named acts — **Supersede** and **Correction** —
that are the only ways a closed verdict moves.

After this phase, streaks are real and reproducible. This is where the
project's correctness lives.

## User Stories

1. As the single user, I want a Habit scheduled by weekday set, so that
   "weekdays only" is expressible without exempting weekends by hand.
2. As the single user, I want a Habit scheduled N times a week, so that "gym
   3× a week" does not force me to name which days.
3. As the single user, I want my N-per-week week anchored to the day I
   started, so that starting on a Wednesday does not owe a full quota in four
   days.
4. As the single user, I want my weekday habit safe over a weekend, so that a
   non-scheduled day can never break a streak.
5. As the single user, I want at most one completion per habit per day, so
   that double-logging cannot inflate a streak.
6. As the single user, I want a **Cap** I stay under, so that calories and
   frivolous spend have a ceiling.
7. As the single user, I want a **Floor** I reach, so that protein and sleep
   have a minimum — the case that broke the name "Limit".
8. As the single user, I want abstinence expressed as `Cap 0`, so that quitting
   something needs no separate feature.
9. As the single user, I want **Remaining** answerable at any moment, so that
   "how much am I still allowed today" has an instant answer.
10. As the single user, I want Remaining to go negative and keep counting, so
    that the gauge stays honest after I blow it.
11. As the single user, I want **Pace** on multi-day periods, so that "$30
    left" and "$30 left and it's only the 8th" read differently.
12. As the single user, I want Pace to be purely informational, so that a
    projection can never break a streak I have not actually broken.
13. As the single user, I want a **Breach** the moment I cross a Cap, so that
    the warning arrives while I can still change the outcome.
14. As the single user, I want no hard stop on a breach, so that the app never
    pretends it can prevent me eating.
15. As the single user, I want the overshoot recorded but the breach binary, so
    that $1 over and $100 over both break the streak and only one of them is
    remembered as worse.
16. As the single user, I want one Entry to count against several Allowances,
    so that "Takeaways inside Frivolous" works without a hierarchy.
17. As the single user, I want a mis-typed Entry voided rather than erased, so
    that the correction is visible in history.
18. As the single user, I want a **Streak** derived from my log, so that no
    counter can drift out of agreement with what I actually did.
19. As the single user, I want today's undone habit to break nothing until
    midnight, so that the day is not lost before it is over.
20. As the single user, I want **Best** kept forever, so that losing a streak
    never erases having achieved it.
21. As the single user, I want a **Shield** earned at 10, 25, 50 and 100, so
    that consistency buys me a cushion.
22. As the single user, I want to hold at most two shields, so that a streak
    always stays losable and therefore still means something.
23. As the single user, I want a shield spent automatically and announced, so
    that I find out a miss was absorbed rather than discovering it later.
24. As the single user, I want a shielded period held, not advanced, so that a
    forgiven day is not counted as a day I did it.
25. As the single user, I want shield pools strictly separate, so that a blown
    calorie day can never burn the shield protecting my gym streak.
26. As the single user, I want to **Pause** for a holiday or an injury, so that
    nothing is expected and nothing breaks.
27. As the single user, I want a partially-paused period I already met to close
    `met`, so that pausing never costs a period I had earned.
28. As the single user, I want a second holiday not to erase the first, so
    that pauses are intervals rather than a column pair.
29. As the single user, I want tightening a Cap at 3pm to take effect tomorrow,
    so that it cannot retroactively breach what I already ate.
30. As the single user, I want a mid-period change judged on a blended bound,
    so that one month yields one verdict rather than two.
31. As the single user, I want **Correction** as a separate, quieter act, so
    that asserting the past was *different* is never confused with changing it
    going forward.
32. As the single user, I want the app never to infer which I meant, so that no
    tuned threshold makes an irreversible choice about my history.
33. As the single user, I want to log yesterday's gym session and get my streak
    back, so that honest late logging is not punished.
34. As the single user, I want a **Backfill** never to lower my **Best**, so
    that remembering something late cannot cost me a record.
35. As the single user, I want changing a Cap to a Floor refused, so that I
    archive and start clean rather than owning a streak spanning two
    incompatible meanings.

## Implementation Decisions

### Habit

- **Schedule is either a set of weekdays (daily = all seven) or a target
  number of times per week.**
- **The schedule is a Version, not a column** — read as-of-the-date, so
  changing 3×/week to daily never re-judges last March.
- ⚠️ **Switching *between* the two schedule kinds is refused, not versioned.**
  The two count different periods, so a streak spanning both is not a number.
  Archive and create anew.
- ⚠️ **The Habit row carries no `state` column.** Pausing is an interval —
  see below.
- **Completion:** at most one per Habit per date. It is *domain truth* **and**
  the economy's only record of that night (phase 5 depends on this).

### Allowance

- **Direction is `Cap` (`at_most`) or `Floor` (`at_least`).** A Floor has no
  mid-period event — it can only settle at close, because you can always still
  eat more protein.
- ⚠️ **Direction and period are not editable at all.** Cap↔Floor and day↔month
  change what a period *is*, so there is no continuity to version. Archive and
  create anew.
- **The bound is a Version**, read as-of-the-date.
- ⚠️ **No `active` flag.** Ending one sets **`archived_from`**, a date: it
  stops being due from that day and **stays due before it**.
- **Entry:** append-only, voidable, direction-neutral (for a Floor you are
  contributing), **never an Item**, and **many-to-many with Allowances** —
  one $12 lunch counts *fully* against both a `Frivolous` Cap and a
  `Takeaways` Cap. Consumption is no more a partition of spend than Goal
  progress is a partition of effort.
- ⚠️ **An Entry always names at least one Allowance.** There is no `Unsorted`
  fallback: `Remaining` is a fold, so an unplaced Entry would not queue — it
  would make the gauge silently wrong. Phase 8's bot asks rather than guessing.
- **Remaining** = bound − consumed, answered at any moment, **negative and
  still counting** once breached.
- **Pace** = `Remaining ÷ days left`, **absent on daily Allowances** where
  elapsed hours are noise. Never breachable, never streak-affecting.
- **Breach** fires **on crossing**, mid-period. **No hard stop.** Overshoot
  magnitude recorded on the period; the breach itself binary for streak
  purposes.

### The shared period-outcome module

⚠️ **This is a real unit that neither entity owns.** Both consume it.

- Four outcomes: `met`, `failed`, `shielded`, `paused`.
- Each entity decides what *produces* each outcome — a Habit is `met` by a
  Completion, an Allowance by closing within bound — and the Streak, Best and
  Shield rules then run **over the resulting sequence alone**. That is why
  streaks are written once without the entities being merged.

| Rule | Behaviour |
|---|---|
| **Streak** | Consecutive `met` periods. Derived, never stored. A period breaks a streak only once **closed** — today's undone habit and today's un-blown Cap break nothing until midnight. Strict reset to zero; no automatic forgiveness. |
| **Best** | Highest streak ever reached. ⚠️ **Stored** — LVTM-0006's single exception, and deliberately *not* `max(fold)`. A **Correction** re-folds it and may lower it; a **Backfill** never does. |
| **Shield** | Earned at streak 10, 25, 50, 100 and every 100 after — each costing more than the last. **Hold at most two.** Spent automatically when a period closes `failed`, and announced. Streak **held, not advanced**. Pools **per Habit and per Allowance, strictly separate**. A shielded Allowance period still records its overshoot. |
| **Pause** | ⚠️ An **append-only dated interval** with a start and an optional end, voidable, **never a column**. A `paused_from`/`paused_until` pair lets a second holiday erase the first; a `state` flag re-reads today's pause against all past periods. An open-ended row is paused indefinitely. |

⚠️ **A partially-paused period closes `met` if it was met, else `paused`.** A
Pause means nothing was ever expected, so it must never cost a period you had
already earned.

### Versions, Supersede and Correction

- A **Version** is one dated configuration row with an `effective_from`,
  **read as-of-the-date**, on a typed side-table. The invariant from phase 1
  holds: *if the fold reads it, it is not a column on the entity*.
- The membership test is `mark(day) = satisfied ÷ required` — **anything that
  formula reads is versioned** (LVTM-0024). That deliberately catches three
  fields that **erase** history rather than re-price it: a Habit's schedule, an
  Allowance's bound, and (phase 4) a Task's due date. It deliberately
  *excludes* `area`, `name` and a Measured Goal's `target_value`, none of which
  the fold reads.
- **Supersede** — appending a new Version. **The ordinary edit, and the
  default.** Lands at `effective_from` = **the next boundary of the smallest
  unit the field divides into**: the next *day* for a divisible quantity, the
  next *period* for an indivisible count. ⚠️ **Never today**, so tightening a
  Cap at 3pm cannot fire a Breach for what you consumed under the old bound.
- **A multi-day period spanning two versions is judged against the
  day-weighted blend**, so ⚠️ **a period never holds two configurations and
  never yields two verdicts.** A month edited on the 14th:

  ```
  effective bound = 2400 × (14/30)  +  2100 × (16/30)
                    └ old, 14 days ┘   └ new, 16 days ┘
  → one bound, one verdict, one streak outcome, one heatmap mark
  ```

  *(Arithmetic fixed by ticket 15; splitting the period instead would put two
  verdicts in a single heatmap cell, which LVTM-0022 forbids.)*
- **Correction** — editing a Version **in place**, asserting the recorded
  value was **never true**. History re-folds and **Best** may fall.
- ⚠️ **The app must never infer which was meant from the size of the change.**
  A threshold deciding that 2400→240 "looks like a typo" is a tuned number
  making an irreversible choice about someone's history. Phase 7 keeps the two
  visibly separate in the UI; this phase keeps them separate in the model.
- **Backfill** — answering for an already-closed period — **needs no
  mechanism**. Because nothing derived is stored, a late Completion or Entry
  simply changes what the next fold returns. ⚠️ It runs in reverse too: a Cap
  backfill *revokes a fake `met`*, since a period with nothing consumed closes
  trivially under bound.
- **Archive** — `archived_from`, a date. Also the escape hatch for every
  refused edit above.

## Testing Decisions

**What makes a good test here:** it constructs a log and asserts the folded
answer. Because nothing is stored, a test is always *(logs, versions, as-of
date) → figure* — no setup of intermediate state, no mocking, no ordering
dependence. This is why the fold seam was chosen: these combinations are
effectively unreachable through HTTP.

Tested at the **`core/` fold seam**, exhaustively. Phase 6 adds a thin
API-level pass over the same behaviour.

- **Period outcome sequences** — property tests over generated sequences of
  `met/failed/shielded/paused`, asserting streak, best and shield balance. Run
  the *same* suite against both a Habit and an Allowance to prove the module is
  genuinely shared rather than duplicated.
- **Shields** — earned exactly at 10/25/50/100 and every 100 after; the cap of
  two is never exceeded; spending holds the streak rather than advancing it;
  ⚠️ a Habit shield is never spendable on an Allowance failure.
- **Pause** — overlapping and nested intervals; an open-ended interval; ⚠️ a
  partially-paused period that *was* met closes `met`, not `paused`; a voided
  pause re-folds correctly; two holidays where the second does not erase the
  first.
- **Supersede** — `effective_from` never lands today; a 3pm Cap tightening
  fires no Breach for earlier consumption; the day-weighted blend matches the
  worked arithmetic above; ⚠️ a spanning period yields exactly **one** verdict.
- **Correction vs Backfill** — the pair that must not be conflated:
  a Correction may lower **Best**; ⚠️ a Backfill **never** lowers it; a Cap
  backfill revokes a fake `met`.
- **Refused edits** — schedule-kind switch, Cap↔Floor, day↔month are all
  rejected with a message pointing at Archive.
- **Entry M2M** — one Entry moves two gauges fully, not fractionally; voiding
  it moves both back.
- **Remaining and Pace** — negative-and-counting after breach; Pace absent on
  daily; Pace never affects an outcome.

**Prior art:** phase 1's period module tests. This phase's generated-sequence
suite becomes the prior art for phase 5's economy folds, which run over the
same outcomes.

## Validation gate

Phase 4 does not start until all hold:

- [ ] The outcome-sequence suite passes **identically** for Habit and
      Allowance.
- [ ] Shields: earned at the right streaks, capped at two, pools separate,
      held-not-advanced.
- [ ] A partially-paused met period closes `met`.
- [ ] Supersede never lands today; a spanning period yields one verdict from
      the blended bound.
- [ ] ⚠️ Correction may lower **Best**; **Backfill never does**.
- [ ] All three refused edits are refused, pointing at Archive.
- [ ] No stored counter anywhere — grep-level assertion that no running total,
      streak count or balance column exists.

## Out of Scope

- **XP, Forgone, Level and the heatmap Mark** — phase 5. This phase produces
  the outcome sequence they fold over, and nothing economic.
- **Goals** — phase 4, including the Goal↔Habit and Goal↔Allowance links.
- **Any UI** for Supersede/Correction — phase 7 owns the version-history
  strip that carries the distinction's entire weight.
- **The nightly job** — phase 9. Note that because nothing derived is stored,
  ⚠️ **a missed night is a non-event**; there is no catch-up to build.
- **Notifying a Breach** — phase 9. This phase fires the *event*; who hears
  it is decided there.

## Further Notes

⚠️ **The riskiest thing a builder can do in this phase is add a counter.** A
`current_streak` column, a `shields_held` integer, a running `consumed` total —
each is an obvious optimisation and each reopens LVTM-0006. The reason is not
purity: it is that a stored counter and a fold *will* disagree after a
backfill, and the disagreement is silent. Ticket 16 found exactly this bug in
shipped decisions before any code existed.

The second risk is treating the period-outcome module as a Habit feature that
Allowance borrows. It is owned by neither. If the shared test suite cannot run
unmodified against both, the module has quietly grown an owner.
