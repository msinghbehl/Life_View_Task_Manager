# Area page

Every Area renders through one generic layout (LVTM-0017), a **review** surface, not the live gauge. Its sections are Allowances, Habits, Discipline, Goals, Measured and a "Last 30 days" heatmap. Each creatable section has exactly one dashed create affordance, and an empty section shows the shared empty state.

## Sub-features

- `hub` makes the Areas tab list all six seeded Areas (pinned first) plus the Curation links (Sweep, Motivation library).
- `sections` renders each `h2` eyebrow with its count, and the empty state when the count is 0.
- `habit-figure` shows the streak beside each Habit as `Nd`; an N-per-week Habit shows its progress through the week instead.
- `goal-absorbs` renders a linked Habit or Allowance inside its Goal's block and nowhere else on this page (LVTM-0019).
- `missing` makes `/areas/<bad id>` render `h1 "No such Area"`.

## How to get to it (user POV)

- `Areas` in the bottom bar, then the Area's link. It opens `/areas/<id>`, and Fitness is id 1 on a fresh DB.

## Driving it with pw.mjs

Preconditions:

- To see non-empty sections, seed through `habits.py`, `allowances.py` and `goals.py` with `--area <Label>`. Run `python scripts/<x>.py --help` for each script's flags.

- **Open.** `navigation "Primary"` then `link /Areas/`, then `link /^Fitness/`. `heading "Fitness" level 1` appears.
- **Sections.** Each of `Allowances`, `Habits`, `Discipline`, `Goals`, `Measured` and `Last 30 days` is an `h2` with a count. With nothing seeded, each shows `Nothing here yet`.
- **Create affordance.** `link /Add a Habit/` points at `/create?kind=habit&area_id=1`. Continue in [create-entity.md](./create-entity.md).
- **Missing.** `page.goto('/areas/9999')`. `heading "No such Area"` appears.

## Gotchas

- `/areas` is both a SPA route and a JSON API route. A hard navigation is served `index.html` because the browser sends `Accept: text/html` (ticket 77). `curl` without that header gets JSON, so do not use curl to "check the page".
- Discipline and Measured are secondary views of the Allowance and Goal rows, so they deliberately have no create affordance.
- The page reads through React Query with a 10s `staleTime`. After a write from another page, see create-entity's Gotchas.
