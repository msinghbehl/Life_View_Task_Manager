# 73 — Bug: completing a Task never refreshed the page

Status: **shipped**
Reported by: the user, 2026-09-12, from real use on an iPhone

> *"when I tried clicking on my iPhone the webUI to mark or click on the
> task checkbox it felt like it didn't register it, but then I refreshed
> the app and it had picked it up, is this expected behavior?"*

**No — it was a bug, and the write was never lost.** `POST
/items/{id}/complete` succeeded every time; the page just never refetched.

## Root cause: an invalidation key that matched nothing

```ts
// TaskRow.tsx, before
onSuccess: () => queryClient.invalidateQueries({ queryKey: ['widget'] }),
```

No list query is keyed `['widget']`. The task lists are
`['filtered-list', opts, scope]` (`hooks/useWidgets.ts`). So the
invalidation matched **zero** queries, React Query kept serving its cached
(open) list, and the row stayed unticked until a manual reload refetched
from the server.

⚠️ **It was a near-miss, not a total miss**, which is why it looked
plausible: `NutritionTodaySection` *is* keyed `['widget','nutrition',…]`,
so `['widget']` refetched the nutrition list — the one thing completing a
Task cannot change — and none of the two lists that hold the row.

The user's description maps exactly onto the code: `data-done` went
`no → pending → no`, because `complete.isPending` gave real feedback
during the request and then the fresh-looking stale cache came back.

⚠️ **An invalidation key is a hand-typed string with nothing to check it
against.** `tsc` is clean either way; the failure is silent and only
visible in a browser. Same family as [72](./72-bug-a-dollar-entry-was-scaled-twice.md)'s
two `amount: string` conventions and [66](./66-bug-the-consistency-heatmap-was-invisible.md)'s
mistyped `HeatmapDay.state` — **three bugs now where the type system was
satisfied by the mistake.** Audited the other seven `invalidateQueries`
call sites; all resolve correctly.

## The fix

`TaskRow` now invalidates the keys a completion really moves: the task
lists, the heatmap Mark, the Level/XP badge, Growth's XP figures, and the
nutrition list it was already (accidentally) refreshing.

## ⚠️ The e2e suite was largely dead, and that is the bigger finding

This bug lived in a component with e2e coverage. The coverage could not
have caught it, and four *other* tests across three spec files were
already failing or unfalsifiable. All now fixed:

| Test | Why it was dead |
|---|---|
| `forms.spec`: backdating | `DEFAULT_GAUGE_ITEM` is `period:'week'`; ticket 57 opens only the `day` group, so `.gauge-row__add` sat in a collapsed section — **timed out** rather than failing loudly |
| `forms.spec`: garbage amount | same |
| `accessibility.spec`: focus trap | same |
| `accessibility.spec`: reduced motion | same |
| `forms.spec`: Tab cycling | `new Date().toISOString()` is **UTC** — it asked for *tomorrow's* heatmap cell after 5pm Pacific, so it passed all morning and failed all night. Ticket 56's exact defect, inside a test. |
| `today.spec`: section order ×2 | asserted the pre-57 order (`What's left · Habits · Due today · Open loops`); also read `h2 > span:first-child`, which now returns the collapse caret — it compared `['▾','▸','Anytime']` against prose |
| `today.spec`: truncation | targeted `#due-today-heading`, no longer rendered on `Today` — so it matched **zero** rows and `toHaveCount(40)` could only ever fail, never catch a truncation |

⚠️ The fixtures also used `kind: 'task'` / `status: 'open'` **lowercase**,
while the API returns the DB's own `'Task'` / `'Open'`. Since
`completable={item.kind === 'Task'}`, every fixture task rendered with
**no checkbox at all** — so the entire completion affordance was untested
by construction. That is how a broken checkbox shipped under green tests.

The shared `DAY_USD_GAUGE` fixture now lives in `fixtures.ts` with the
reason attached, so the next `.gauge-row__add` test does not rediscover
this.

## Also fixed: a contrast regression of my own

Axe flagged `.cal__out` — the out-of-range day numbers in ticket 67's
`MonthCalendar` — at **1.65:1**, "serious". `opacity: 0.35` over
`--ink3` faded an AA-compliant token until it failed.
[LVTM-0028](../../docs/adr/0028-the-visual-language-is-sodium-instrument-light-first.md)
solves each theme against its own ground; recession belongs in the token,
not in an opacity multiplier. Dropped the `opacity`.

## Verified

- 2928 Python tests pass, ruff clean, `tsc --noEmit` clean.
- `today.spec` 8/8, `forms.spec` 7/7, `accessibility.spec` 15/15.
- Mutation-proven: restoring `['widget']` drives `data-done`
  `no → pending → no` and the assertion fails — the user's exact symptom.
