# 158 — Gym polish: a Gain on the receipt, days since each muscle, two small bugs

Status: needs-spec
Raised by: the orchestrator's backlog triage, 2026-11-14, agreed by the user

One pass, four small pieces:

1. **A Gain rides the finish receipt** (was [134](../shipped/134-a-new-best-rides-the-finish-receipt.md),
   folded in 2026-11-28). When finishing a Session records a **Gain**
   (LVTM-0039: beats the exercise's 3-week best set, 3+ reps, higher
   `epley_strength`), `SessionFinished` says so: caused by a write, so it
   rides that write's receipt (LVTM-0015) and needs no push. ⚠️ Use 147a's
   `core.training.gain.session_gains`, not 134's original "new best e1RM"
   (`exercise_pr_e1rm`, all-time): two definitions of "you got stronger"
   would let the receipt and the Stall rule disagree about the same set.
2. **Days since each muscle was trained** (was
   [136](../shipped/136-days-since-each-muscle-was-trained.md), folded in
   2026-11-28): beside coverage's weekly sets per muscle, how many days ago
   each muscle last got a logged set. A plain fold over the set log.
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

134 and 136 are folded in above and closed as merged into 158.

5. **The measured Goal block's `.goal-ends` line overflows the panel at
   iPhone SE width** (found by 147b's `goal-plan` journey, step 4; older
   than 147b).
