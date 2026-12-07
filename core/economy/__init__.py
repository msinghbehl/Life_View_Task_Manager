"""The XP economy: every fold that prices pre-commitment.

Per-entity folds (`habit_units`, `allowance_units`, `goal_task_units`)
return `events.PricedEvent`s, which `price` and `xp_rates` value as of their
date. `fold` sums them into the windowed `growth`, `forgone` and `lost`;
`area`, `monthly` and `explain` break those down; `level` holds the one
unwindowed figure; `heatmap` draws the same economy as one Mark per day
(LVTM-0022). There is no ledger: all of it is folded on every read
(LVTM-0026).

Moved here from flat `core/` on 2026-11-02 (ticket 126, item 4), once
ticket 124's `economy_monthly` had landed. The `economy_` prefix dropped.
"""
