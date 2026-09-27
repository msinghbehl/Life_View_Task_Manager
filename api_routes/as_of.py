"""Reading a widget as of a past day — the `as_of` parameter (ticket 104).

⚠️ **`as_of` and `today` are two different parameters and conflating them
is the bug this module exists to prevent.**

    as_of  -- which day am I LOOKING AT
    today  -- how far real history has actually RUN

They are equal on the live page and differ on every historical read, and
the folds already depend on the distinction:

  - `current_streak(conn, id, D)`, `remaining(conn, id, D)`,
    `current_period_progress(conn, id, D)` all want **as_of** — they
    answer "what was true at the end of that day".
  - `core.economy_fold._fold_everything(conn, today)` wants **today** —
    it decides which periods have CLOSED, and a period that closes on
    `today` is deliberately not yet priced as a failure. Passing `as_of`
    there would judge the viewed day as settled when it may not be, and
    passing `today` to the first group would show today's streak against
    a historical day.

This is not hypothetical. Comparing folds across database backups with a
single shared `today` produced a fabricated `forgone` of 70–80 XP against
a true 50, because every in-progress day was judged as a closed, entirely
unmet one. Same trap, one layer down.

⚠️ **A historical read is a FOLD, never a stored snapshot** (LVTM-0006).
It therefore shows the viewed day *as it stands now* — after any Backfill
or Correction since — not as it looked at the time. That is the right
answer for "how did I do", and it is the only one that can never
contradict the heatmap, which is the same economy drawn a second way
(LVTM-0022, LVTM-0026).
"""
from __future__ import annotations

from datetime import date

from fastapi import HTTPException


def resolve_as_of(raw: str | None, today: date) -> date:
    """The day a widget should report on: `raw` when given, else `today`.

    ⚠️ A future `as_of` is refused rather than clamped. Clamping would
    answer a question about tomorrow with today's figures and look
    perfectly plausible — the shape of false success CLAUDE.md rules out.
    """
    if raw is None:
        return today
    try:
        parsed = date.fromisoformat(raw)
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail=f"{raw!r} is not a valid ISO date"
        ) from exc
    if parsed > today:
        raise HTTPException(
            status_code=400,
            detail=(
                f"as_of {parsed.isoformat()} is in the future -- there is nothing "
                "to report on a day that has not happened."
            ),
        )
    return parsed
