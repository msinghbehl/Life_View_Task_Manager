# 51 — UI: label the sub-groups, and put Tasks in the day they are due

Status: shipped 2026-09-07
Reported by: the user, first day of real use

> *"I still don't like the UI for how the today, this week and month
> allowances, habits etc show up and then tasks are mixed at the bottom
> too"*

## What [48](48-ui-group-today-by-cadence.md) got half-right

48 grouped by cadence, which was the right axis. It left two problems:

1. **Inside a group, nothing was labelled.** The `Today` group was
   fifteen consecutive rows — nine habits, then six gauges — with no
   marker where one kind ended and the other began. Grouping without
   labelling just moves the wall.
2. **Tasks were still a separate section at the bottom.** A Task due
   today is a thing you owe today; putting it below the monthly savings
   floor answers a different question from the one the page asks.

## D1 — every group names its parts

```
TODAY        20
  HABITS      9
  ALLOWANCES  6
  TASKS       5
THIS WEEK     9
  HABITS      6
  ALLOWANCES  3
THIS MONTH    5
  ALLOWANCES  5
ANYTIME       1
```

A `.subhead` is deliberately quieter than the `.eyebrow` naming the
period: the period is the primary split (48's decision) and the kind is
secondary within it. A sub-group with nothing in it renders nothing.

## D2 — Tasks due today live in Today

`DueTodaySection` is deleted and its query moved into the day group.
"What do I owe today" is one question, so habits, allowances and dated
Tasks answer it together.

⚠️ Only the **day** group takes Tasks. A Task has a due *date*, not a
cadence — there is no such thing as a weekly Task here — so folding the
same list into the week and month groups would list it three times.

## D3 — "Open loops" is now "Anytime"

Dateless open Items. The old name invited the reading that something had
been *left* open by a failed action, which is exactly how the user read
it when a Note landed there while a Task refused to close
([50](50-bug-a-task-could-not-be-completed.md)).

Its rows now carry the same completion control as the Today group, since
a dateless Task is still a Task you can finish.

## Unchanged

One scope, `window=today`, no range control.
[LVTM-0020](../../docs/adr/0020-today-acts-growth-reviews.md) keeps
`Today` acting and `Growth` reviewing; this reorders and labels the same
live figures and adds no new one.
