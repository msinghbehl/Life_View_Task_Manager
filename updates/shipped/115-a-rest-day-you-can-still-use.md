# 115 — A rest day you can still use, on a screen that fits

Status: **shipped**
Asked for by: the user, 2026-10-03

> *"Today is saturday and I understand that it's a chill day ... but I
> can't seem to even register anything today, everything seems greyed
> out. Also ... because we added a plus sign to add in allowances and
> others in mobile display, I can't see that sign unless i drag the
> screen to little left."*

Two defects, both mine, both shipped green.

## 1. The rest day prevented the one thing it promised

```tsx
notDue={notDue || !!h.paused}        // CommitmentsByPeriod
if (notDue) return <span className="task-check task-check--none" />;  // HabitTick
```

`paused` was folded into `notDue`, which renders a **blank slot instead
of a control**. So on the first Saturday after ticket 103 shipped, every
daily Habit lost its tick.

⚠️ That is the exact opposite of what a rest day is for. LVTM-0024's
"met wins over paused" means a paused period logged anyway still closes
MET and still earns — measured when 103 was built:

```
FROZEN day, done anyway  -> met, earned 10, forgone 0, no streak break
```

Ticket 103's own promise was *"I still want to see if I can do some of
the things this day and earn experience from it"*, and the UI made that
the one impossible thing.

The two states are different and LVTM-0022 already says so:
`period_required === 0` has **no period to log against** (blank is
right); `paused` has a period that is simply **not owed** (the tick
stays). Both are now pinned separately.

## 2. The row did not fit a phone

Ticket 98's freeze control pushed the gauge row past the viewport:

```
+ ends at 419.625px on a 390px screen
```

`.gauge-row__add` — the control reached for most — sat 30px off the right
edge, reachable only by dragging. Below 430px the freeze control now
keeps its glyph and its 30-day count and drops only the word; the count
is deliberately **not** what gets dropped, since it is the half that
makes freezing honest (ticket 98).

## ⚠️ Why neither was caught: the suite had no phone

Every Playwright project was a **desktop** viewport, on an app whose
CLAUDE.md says *"mobile-first — the iPhone is a primary viewing
surface"*. The suite had never once rendered the app at phone width.

A `mobile` project (iPhone 13) now runs `today.spec.ts` and a new
`mobile.spec.ts`. ⚠️ Those tests measure **geometry against the
viewport**, not visibility: Playwright counts an off-screen-but-
scrollable element as visible, which is precisely how a 30px overflow
hid. Asserting `toBeVisible()` would have passed throughout.

## ⚠️ A third failure, and I blamed the wrong change

`heatmap-greyscale.visual.spec.ts` was also red. `git log` said the only
change to that render path since the snapshot was **my** ticket 104, so I
assumed I had caused it. Reading the two images said otherwise:

```
expected   "September 2026"
actual     "October 2026"
```

The fixture builds its dates from `new Date()`, so the calendar renders
the current month and the six Marks land on different weekday columns
every month. **The test fails at every month boundary** and would have
gone red on 2026-10-01 whatever I had done.

The file's own header documents the *previous* drift — a hard-coded
August fixture rendering zero cells — fixed by switching to "this month".
That fix cured the shape test and made the visual one time-dependent
instead. `page.clock.setFixedTime` now satisfies both at once: fixture
and rendered month agree, and the layout is identical every run forever.

Git blame suggested an owner; the artifact settled it. The ownership
heuristic was wrong and would have had me "fix" working code.

## Proof

```
MUTANT fold paused back into notDue     1 failed (the rest-day tick)
MUTANT restore the freeze label on mobile  + ends at 419.625px -> 1 failed
e2e  chromium + mobile               312 passed
python                              3837 passed
```
