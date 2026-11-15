# 158 — Gym polish: a new best, days since each muscle, two small bugs

Status: needs-spec
Raised by: the orchestrator's backlog triage, 2026-11-14, agreed by the user

One pass, four small pieces:

1. **[134](134-a-new-best-rides-the-finish-receipt.md)**: a new best e1RM
   says so on the finish screen (rides the write's receipt, LVTM-0015).
2. **[136](136-days-since-each-muscle-was-trained.md)**: days since each
   muscle last got a logged set, beside coverage's weekly sets.
3. **Search: "chin ups" misses Chin-Up first** (154's known weak spot). A
   2-character name word (`up`) only matches a query word exactly, so `ups`
   never matches it. A plural rule (`ups` ~ `up`) would fix it; check it
   does not regress 154's acceptance list.
4. **Sticky chrome that does not stick, and controls under the tab bar on a
   small phone.** 148 found `.page__scroll` is an inert overflow ancestor,
   so `position: sticky` inside it never sticks; `/train` opted out with
   `page__scroll--flow`. Other pages with sticky parts likely have the same
   problem (`shell.css`, `training.css`, `training-sheets.css`). On iPhone
   SE, `dusk-shell-growth` had to centre the Growth chart-view radio
   because a plain scroll left it under the tab bar (156): check
   `scroll-padding` against the tab bar and sticky header heights.

Fold 134 and 136 into this ticket when the spec is written; close them as
merged into 158.

5. **The measured Goal block's `.goal-ends` line overflows the panel at
   iPhone SE width** (found by 147b's `goal-plan` journey, step 4; older
   than 147b).
