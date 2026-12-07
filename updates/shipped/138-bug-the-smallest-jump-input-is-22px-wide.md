# 138 — bug: the "smallest jump" input is 22px wide

Status: shipped — fixed in 7961d66, live since the 137–146 ship (moved 2026-11-14 backlog triage)
Batch: first live gym session feedback (137–143)
Found by: the user, 2026-11-09 ("Earned a jump interface asks for smallest jump but input not visible")

## Root cause

The `needs_increment` prompt puts a text input and a `<Button>` in one flex
row. `.btn` is `display:block; width:100%`, so the button took the row and
the input measured **22px** wide on an iPhone 13 (measured by the real-server
drive). `web/src/components/ui/button.css` already documents this exact
failure from the Inbox and ships `.btn--inline` for it.

## Fix

`className="btn--inline"` on the prompt's Save button. Input now measures
232px; typing `5` and Save writes `slot.increment = 50`
(`.verify-runs/evidence/2026-11-10T02-55-08-367Z-prove-137-138/`).

## The lesson, encoded (owned by 142)

This is the second time. A CSS comment did not stop it, so 142 adds a
structural check: every `verify-lifeview` journey step fails when a visible
input or button renders narrower than 24px.
