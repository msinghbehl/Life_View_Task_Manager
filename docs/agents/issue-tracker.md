# Issue tracker: Local Markdown (folder kanban)

Issues, the wayfinder map, and the PRD for this repo live as markdown files in
`updates/`. The folder a file sits in IS its progress state:

- `updates/backlog/` — not started. New issues are created here.
- `updates/in-progress/` — being worked on. Move the file here when you start.
- `updates/shipped/` — merged and verified. Move the file here when done.
- `updates/MAP.md` — the wayfinder map (see `/wayfinder`).
- `updates/PRD.md` — the parent PRD, once one exists.

## Conventions

- Issues are `updates/<state>/<NN>-<slug>.md`. The next number is
  max across ALL three folders + 1 (numbering never resets or reuses).
- Triage state is recorded as a `Status:` line near the top of each issue file
  (see `triage-labels.md` for the role strings). Triage status and kanban
  folder are independent: `Status:` says how ready the issue is; the folder
  says how far along the work is.
- Comments and outcomes append to the bottom of the file under a
  `## Comments` heading.

## Wayfinding operations

This tracker has no native issue-linking, so wayfinder tickets use body
conventions instead of platform features:

- **Type**: a `Type: wayfinder:<research|prototype|grilling|task>` line near
  the top of the ticket.
- **Blocking**: a `Blocked by:` line listing the blocking ticket(s) by title
  + relative link. A ticket with no `Blocked by:` line, or where every listed
  ticket is in `updates/shipped/`, is unblocked.
- **Claim**: an `Assignee:` line, set to a name/handle before work starts. An
  open ticket in `updates/backlog/` with no `Assignee:` line is unclaimed.
- **Frontier**: scan `updates/backlog/` for tickets that are unblocked and
  unclaimed.

## When a skill says "publish to the issue tracker"

Create a new `NN-slug.md` file in `updates/backlog/` with a `Status:` line.
A new PRD replaces or extends `updates/PRD.md`.

## When a skill says "fetch the relevant ticket"

Read the file with that number from whichever of the three folders contains
it. The user will normally pass the issue number or the path directly.
