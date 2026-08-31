# 26 — Spec: The economy — XP as a fold, and the heatmap Mark

Status: ready-for-agent
Type: spec
Phase: 5 of 10

Blocked by: [25 — Goals & measured Readings](./25-spec-goals-and-measured-readings.md)

Vocabulary: [CONTEXT.md](../../CONTEXT.md) → *Progression*, *Growth*, *Level*,
*Forgone*, *Weight*, *Mark*.
Governing ADRs: [LVTM-0012](../../docs/adr/0012-xp-is-windowed-growth-from-a-baseline.md),
[LVTM-0013](../../docs/adr/0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md),
[LVTM-0014](../../docs/adr/0014-structure-punishes-the-economy-rewards.md),
[LVTM-0022](../../docs/adr/0022-the-heatmap-is-the-economy-drawn.md),
[LVTM-0026](../../docs/adr/0026-the-economy-is-a-fold-not-a-ledger.md),
[LVTM-0027](../../docs/adr/0027-high-water-marks-are-stored-folds-are-not.md).

## Problem Statement

The risk this subsystem was designed against, in the ticket's own words:
*"an invented score can become noise you learn to ignore."* A counter that
only ever climbs carries no information after month one.

Three harder problems sit under that:

- **A booked XP row and a domain log will disagree.** If a completion earns a
  row and that completion can later be backfilled or corrected, the streak and
  the XP window end up describing the same night differently. This is not
  hypothetical — it was found as a live bug in shipped decisions.
- **Retuning must not rewrite history.** Deciding a gym session is worth more
  next year cannot silently re-price what you forwent last March.
- **Two different negatives were being called the same thing.** Failing to do
  something you never started is not the same as destroying a streak you had
  banked, and pricing them identically charges one failure twice.

## Solution

⚠️ **There is no Ledger.** XP is **folded from the domain logs on every read**,
at rates and weights looked up *as of each period's own date* (LVTM-0026). The
completion log **is** the economy, which is why the streak and the XP window
can no longer disagree about the same night.

XP is **growth measured from a baseline**, so every figure is windowed and
⚠️ **no lifetime total exists anywhere in the UI**. The same fold, drawn a
second way, is the heatmap **Mark**.

## User Stories

1. As the single user, I want XP that measures growth rather than a score, so
   that it still tells me something in month twelve.
2. As the single user, I want every figure windowed with its **`since` date**
   shown, so that I can never mistake it for a lifetime total.
3. As the single user, I want 30-day, 6-month, 1-year and all-time windows, so
   that I can look at different horizons of the same fold.
4. As the single user, I want all-time to be just another window, so that it is
   not a separate concept with separate rules.
5. As the single user, I want a **per-Area breakdown**, so that "your Career
   Area earned 4% of your growth this month" is a fact I can act on.
6. As the single user, I want to earn only where I declared a standard in
   advance, so that XP means keeping a commitment rather than doing anything at
   all.
7. As the single user, I want a captured Idea or Note to earn nothing, so that
   typing is not rewarded as though it were doing.
8. As the single user, I want a dateless Task to earn nothing, so that the
   economy is not gamed by adding and ticking trivia.
9. As the single user, I want a dated Task to earn only if the date was set on
   an earlier day, so that setting and completing in one breath is not an earn.
10. As the single user, I want a **Weight** of light, standard or heavy, so
    that a hard commitment counts for more than an easy one.
11. As the single user, I want pricing per **required completion** rather than
    per period, so that the same commitment as a weekday set or as N-per-week
    earns identically.
12. As the single user, I want weight changes recorded with an
    `effective_from` and never overwritten, so that retuning cannot re-price
    the past.
13. As the single user, I want **Forgone** to show what consistency would have
    been worth, so that the cost of inconsistency is visible without being a
    punishment.
14. As the single user, I want **Lost** shown separately from Forgone, so that
    destroying a streak and never starting one are not the same number.
15. As the single user, I want the two side by side and never double-counted,
    so that one failure is priced once.
16. As the single user, I want a failed Goal or Task to register only as
    Forgone, so that I am not charged for losing something I never banked.
17. As the single user, I want overdue Goals and extensions to cost no XP, so
    that the slip count and the extension cap are the punishment.
18. As the single user, I want a spent **Shield** or a **Paused** period to
    cost nothing in either fold, so that the cushion I earned actually cushions.
19. As the single user, I want a **Level** that never falls, so that it is a
    milestone rather than a thing to defend.
20. As the single user, I want the Level to move only a handful of times a
    year, so that each move is an event.
21. As the single user, I want a quadratic curve, so that doing the same amount
    next year as last visibly slows my levelling — because that is a plateau.
22. As the single user, I want no per-Area levels, so that there is one economy
    rather than six competing ones.
23. As the single user, I want logging yesterday's session to restore the XP
    with the streak, so that both read the same log.
24. As the single user, I want a **Correction** able to lower my Level, so that
    asserting the past was fictional actually re-folds it.
25. As the single user, I want a **Backfill** never to lower a high-water mark,
    so that honest late logging is never taxed.
26. As the single user, I want a heatmap day to show `satisfied ÷ required`, so
    that it draws my consistency rather than my busyness.
27. As the single user, I want a day with nothing due to look **different from**
    a day I failed everything, so that a rest day does not read as a failure.
28. As the single user, I want shielded and paused days to have their own
    marks, so that the calendar tells the truth about why a day looks the way
    it does.
29. As the single user, I want re-filing something's Area to re-file its XP
    history, so that filing means what filing means.

## Implementation Decisions

### There is no Ledger

- ⚠️ **The `ledger` table is deleted and must never be built** (LVTM-0026). It
  was designed, specified, and removed before any code existed.
- **Every XP figure folds from the domain logs on read** — Completions,
  Entries, and the two completion dates — at **as-of-the-date** rates.
- Consequence worth stating plainly: **the streak, the heatmap and the XP
  window are three renderings of one fold** and cannot disagree.
- ⚠️ **The only stored economy numbers are high-water marks** (LVTM-0027).

### What earns

Only **pre-committed** things earn, because ⚠️ **every earn must have a
Forgone twin** (LVTM-0013) — and a twin is definable only where a schedule
said something was due:

| Earns | Does not earn |
|---|---|
| A **Habit** period `met` | A dateless **Task** |
| An **Allowance** period closed `met` | A captured **Idea** or **Note** |
| A **dated Goal** achieved | A **Reading** |
| A **dated Task** completed — ⚠️ only if its due date was set on an *earlier day* | An Open-ended Goal |
| Streak milestones | — |

- **Priced per required completion, never per period**, so the same commitment
  expressed as a weekday set or as N-per-week earns identically.
- **Weight** is the effort multiplier — `1` light, `2` standard, `3` heavy.
- **`xp_rates` and `entity_weights` are versioned as-of-the-date lookups**,
  never overwritten. This is what lets retuning affect the future only.

### The four figures

```
Growth    Σ Δ  between a chosen baseline and now      ⚠️ always windowed,
                                                         always with `since`
Lost      Σ Δ<0 in window   destruction of accumulated state
Forgone   the counterfactual — periods due and not met, priced at the rate
          and weight in force at that time
Level     Σ Δ>0, all time — the sole unwindowed figure
```

- ⚠️ **No lifetime total is rendered anywhere in the UI** (LVTM-0012). The
  `since` date is what stops Growth reading as one.
- ⚠️ **Forgone is priced by the *same* lookup as a realized earn**, so the two
  are **one code path branching on `met`**. Do not write a second pricer.
- **Lost applies only to streak-bearing things**, priced as a share of what
  that streak banked. ⚠️ **Goals, Tasks, overdue and extensions cost no XP at
  all** — *structure punishes, the economy rewards* (LVTM-0014). Overshoot is
  never priced.
- ⚠️ **A spent Shield or a Paused period costs nothing in either fold.**
- **Level** folds **positive deltas only**, all time. Quadratic over 100
  levels (`A·n²`), expressing progressive overload. **No per-Area levels.**
- ⚠️ **The Level can never fall — except on a Correction.** The peak is stored
  as **`xp_high_water`**, held on a **Backfill** and re-folded on a
  **Correction** (LVTM-0027). Three stored high-water marks exist in total:
  Habit `best_streak`, Allowance `best_streak`, and this.

### Area attribution

- ⚠️ **Completions, Entries and every XP figure carry no Area of their own** —
  they **inherit from their parent, live, with no historical copy anywhere**
  (LVTM-0026, superseding an earlier decision to stamp `area_id` at award
  time).
- Consequence: **re-filing an Area re-files its XP history**, which is what
  filing means. Phase 7's **Sweep** therefore re-attributes historical XP and
  must show that blast radius in its preview.
- **`AreaShare`** — one Area's windowed XP share plus the computed
  top-earning rival. Renders only where the scope is exactly one Area.

### The Mark

- ⚠️ **A heatmap day is `satisfied ÷ required`, never a count of things done**
  (LVTM-0022) — the XP economy rendered a second way.
- *Required* = every scheduled **Period** closing that day, plus any dated
  **Task** due.
- **Six states:** nothing due, required-and-none-met, partial, all satisfied,
  **shielded**, **paused**.
- ⚠️ **Nothing due and none met are different marks.** Conflating them makes a
  rest day read as a failure — the single most important assertion in this
  phase.
- **A dateless Task completion earns no mark**, exactly as it earns no XP.
- **A Breach gets no state of its own** — the overshoot appears on tap.

### Coaching note

- Generated once at period close and ⚠️ **stored** — since there is no Ledger,
  it is *the only thing in this system written down because it cannot be
  re-derived*.
- Its figures are **generated, not folded**, and can therefore disagree with
  the authoritative numbers. Phase 7 renders it as commentary **beside** the
  numbers, never *as* the number.
- ⚠️ A Correction or Backfill touching its period leaves it quoting numbers
  that have moved, so the repair write **queues a regeneration** and the new
  note **appends** for the same period — latest by `created_at` is current, and
  the note you actually read stays readable. That is a *supersede*, not a
  Correction: it was honest when written and the month underneath it moved.
- Generation and scheduling belong to phase 9; the **storage shape and the
  append-on-repair rule** belong here.

## Testing Decisions

**What makes a good test here:** it builds a domain log, folds it, and asserts
a figure — then mutates the log and asserts the figure moved correctly.
Because there is no ledger, every economy test is a pure function of the same
logs phase 3 and 4 already build, so their fixtures are reused directly.

Tested at the **`core/` fold seam**.

- ⚠️ **The disagreement test, and the reason this phase exists:** construct a
  night, backfill it, and assert the **streak fold and the XP window return
  consistent answers about that same night**. Then corrupt it via a Correction
  and assert they *still* agree. If these can ever diverge, the ledger has been
  reintroduced somewhere.
- **As-of-the-date pricing** — change a rate and a weight today; assert
  last March's Forgone and last March's earn are both unchanged; assert
  tomorrow's differ.
- **One code path** — assert the realized earn and the Forgone counterfactual
  for the same period differ *only* by the `met` branch.
- **What earns and what does not** — the full table above, each case asserted
  explicitly, including ⚠️ a dated Task whose due date was set the same day
  earning nothing.
- **Per-required-completion pricing** — the same commitment as a weekday set
  and as N-per-week earns the same total over a comparable span.
- **Lost vs Forgone** — assert they never double-count one failure; assert a
  failed Goal registers in Forgone and nowhere else; assert overdue,
  extensions and overshoot cost zero.
- **Shield and Pause** — cost zero in both folds.
- **Level** — quadratic curve boundaries; ⚠️ never falls on a Backfill; **may**
  fall on a Correction; no per-Area level exists.
- **Marks** — ⚠️ **a day with nothing due is a distinct state from a day where
  everything was missed**, asserted by name; all six states reachable; a
  dateless Task completion produces no mark; a shielded day is its own mark
  rather than a completion.
- **Area inheritance** — re-file a Habit's Area and assert its historical XP
  moves with it, and that `AreaShare` shifts on both the old and new Area.

**Prior art:** phase 3's generated outcome-sequence suite. This phase folds
over the same sequences, so extend those generators rather than writing new
ones.

## Validation gate

Phase 6 does not start until all hold:

- [ ] ⚠️ The streak fold and the XP window cannot be made to disagree about
      any night, under backfill or correction.
- [ ] Realized earn and Forgone share one code path.
- [ ] Retuning a rate or weight leaves all history unchanged.
- [ ] The earn/no-earn table passes case by case.
- [ ] Level never falls on Backfill; may fall on Correction.
- [ ] ⚠️ Nothing-due and none-met are distinguishable marks.
- [ ] No `ledger` table exists; no XP row is ever written.
- [ ] No lifetime total is computable from any public function.

## Out of Scope

- **Rendering** — the growth panel, the window picker, the Level marker and
  the heatmap are phase 7. This phase produces the figures.
- **Generating the coaching note's prose** — phase 9. Its storage and
  append-on-repair rule are here.
- **Push notifications about XP** — phase 9. ⚠️ Note the standing default:
  streaks, Goals and XP are **web-only** in Telegram, with XP riding write
  receipts and level-ups announced.
- **The Sweep's UI** — phase 7. This phase guarantees the re-attribution is
  correct; that phase shows it before you commit.
- **Tuning the actual constants.** The *shape* is fixed here; the specific
  `A` in `A·n²` and the initial rate table are values to set, not decisions to
  re-open.

## Further Notes

⚠️ **The failure this phase is built to prevent, stated once more.** Ticket 16
asked what a compensating Ledger row should cost after a backfill, listed four
options, and **struck** the one that turned out to be the answer: *fold XP
instead of banking it*. It had been ruled out for reversing an earlier
decision — but that decision's fear (*"you never wake up three levels lower
because a rule changed"*) had already been answered by different machinery,
the as-of-the-date lookups. Deleting the ledger dissolved the bug rather than
patching it.

A builder who adds a booked XP row back — for query speed, for an audit trail,
for anything — reintroduces exactly the divergence this phase exists to make
impossible, and the divergence is silent.
