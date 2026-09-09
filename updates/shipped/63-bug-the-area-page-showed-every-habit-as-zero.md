# 63 — Bug: the Area page showed every Habit as "0d"

Status: shipped 2026-09-08
Reported by: the user — *"when I look in areas, I don't think everything that is captured is being properly updated there"*

## The captures were fine; the page read a field it never asked for

`GET /widgets/streak-panel` returns **different shapes per window** —
current-state figures at `today`, the marks strip at `30d`. That is
[LVTM-0018](../../docs/adr/0018-the-window-is-the-mode-switch.md)'s whole
point (*the window is the mode switch*) and is asserted by
`tests/test_api_window_mode_switch.py`.

The Area page asked only for `30d`, then rendered
`{h.current_streak ?? 0}d`. That window never sends `current_streak`, so
the `?? 0` turned a **missing field into a confident wrong number** —
`0d` beside every Habit however long its real streak was. Which is
exactly what "nothing I captured registered here" looks like.

## ⚠️ My first fix was wrong and a test caught it

I made the API send `current_streak` at every window. That collapses the
two shapes into one and deletes the ADR's distinction —
`test_streak_panel_same_endpoint_two_window_values_two_shapes` failed
immediately, asserting `"current_streak" not in thirty_entry`.

**The API was right; the client was wrong.** Recording this because the
instinct to "just add the field" is strong and the test is the only thing
that stopped it.

## The fix

The page makes **both** calls — `30d` for the strip, `today` for the
figures — and mirrors [48](48-ui-group-today-by-cadence.md)'s rule: an
n-per-week Habit shows its progress through the week, because its streak
stays 0 until the week is satisfied and a bare `0` after a gym visit
reads as *that did not register*.

An absent figure renders as an em dash, never a fabricated `0`.

```
Walk 5,000+ steps  2/3     (was 0d)
Gym                2/3     (was 0d)
Bowl of salad      1d      (was 0d)
Weigh in           ✓ 2d    (was 0d)
```
