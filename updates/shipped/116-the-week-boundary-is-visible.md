# 116 — The week boundary is visible

Status: **shipped**
Asked for by: the user, 2026-10-04

> *"Does allowance and habit sections follow different weeks? It feels
> like habits includes sunday in it's week but allowances resets on
> sunday?"*

Both halves of that were right, and Sunday is the one day it is
unmissable:

```
today                Sunday 2026-10-04
HABITS      week runs  Mon 09-28 .. Sun 10-04   <- today is the LAST day
WEEKLY ALLOWANCES      Sun 10-04 .. Sat 10-10   <- today is the FIRST day
```

## Not a bug — but the invisibility was

LVTM-0008 decides alignment per tracked thing: *does this period have to
reconcile against something outside the app?*

- **A gym week reconciles against nothing** → anchored to the Habit's own
  `start_date`. The alternative punishes a midweek start: a fixed week
  gives a 3×/week Habit begun on a Wednesday a four-day first period that
  still demands three sessions.
- **A dollar week reconciles against a calendar, a statement, a
  paycheck** → fixed, Sunday-start.

The reasoning holds and nothing about it changed. What was wrong is that
**none of it reached the screen**: the row read `4/3` with no hint of when
the 3 resets, so a considered design read as a defect and the user
doubted the system rather than the display.

## The latent hazard behind the question

All six weekly Habits anchor to **2026-09-07, a Monday** — in lockstep by
luck, because they were created the same day. `anchor_date` is written
once from `start_date` and **nothing ever edits it**:

```
made Mon 09-07 (all six)   week  Mon 09-28 .. Sun 10-04
made Thu 10-01             week  Thu 10-01 .. Wed 10-07
weekly ALLOWANCES (fixed)  week  Sun 10-04 .. Sat 10-10
the HEATMAP (fixed)        week  Sun 10-04 .. Sat 10-10
```

The next n-per-week Habit created on anything but a Monday would quietly
run its own week, matching nothing else on the page, permanently.

## What shipped

**1. The row says when it resets.** `Gym 3/3 · resets Mon`, weekly rows
only — a daily Habit resets at midnight like everything else and saying
so on every row would bury the one case that matters.

**2. Creation names the anchor.** LVTM-0029 requires a creation prompt to
name every permanent field in full; `_schedule_line` said
`Schedule (permanent): 3× per week` and never mentioned the week anchor,
which is equally permanent and equally unfixable. The prompt now adds
`Week (permanent): resets Thursdays`, plus a mismatch line **only when it
is a mismatch** — telling someone their first Habit disagrees with nobody
is noise, and noise is how a real warning stops being read.

⚠️ `current_period_progress` is now defined in terms of a new
`current_period`, rather than a second copy of "which period does this
date fall in" being written for the boundary. Two implementations of one
rule is the duplication this codebase keeps getting bitten by.

## Three self-inflicted errors worth recording

⚠️ **Two silent no-op string replacements.** Both edits targeted import
lines that had changed under me (`bufferBandStart` added by the training
work; `ScheduleKind` already imported alongside `create_habit`). The
scripts printed success and changed nothing — `npm run build` and the
test suite caught them, `npx tsc --noEmit` did not. Assert on *every*
replacement, and typecheck with `npm run build` (`tsc -b`), not bare
`tsc --noEmit`.

⚠️ **`git checkout <file>` to undo a mutant discarded the real change
with it.** The file had uncommitted work; the mutation test then "failed
after restore" and the cause was the restore, not the code. Back up to a
temp copy and restore from that — the same hazard as the stash note.

## Proof

```
MUTANT row stops reporting its reset day   1 failed
MUTANT prompt stops naming the anchor      2 failed
python                                  3853 passed
e2e chromium + mobile                    312 passed
```
