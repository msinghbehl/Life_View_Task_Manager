# 180 — `/areas/<non-numeric>` fires widget requests with `area_id=NaN`

Status: ready-for-agent
Found 2026-12-07 by the 178 implementer.

Opening `/areas/abc` makes the remaining-gauge, streak-panel, heatmap and
other widgets request `?area_id=NaN`; the API answers 422. That flaked
`area-page-redesign [iPhone SE dark]` in verify-all once (two console 422s
when the journey outlived the requests).

Fix: the Area route parses its id once; a non-integer id renders the "no such
Area" state and fires no widget request. Playwright: `/areas/abc` makes no
`NaN` request (assert on `page.route`). Gate: `scripts/verify-all`.
