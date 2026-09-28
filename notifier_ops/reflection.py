"""The morning and evening reflections (ticket 105).

> *"Reinforce to my mind that I am rewarding my effort not the final
> result ... a positive note on how far I have come ... end my day with a
> good reminder that I showed up."*

## Why this exists at all

The system only ever spoke to you about failure. `build_checkin` returned
`None` on a quiet day ("zero questions, zero fact lines worth showing")
and `build_last_call` returns `None` unless something is at risk. So
**silence meant you did well and a message meant you had problems** —
precisely the association the request is trying to break, trained daily.

The quote was already written, already rotating, already wired into the
morning bubble. It was simply gated behind having something wrong.

## The rules these lines obey

⚠️ **Counts, never rates.** Every figure is an act you performed.
`satisfied ÷ required` falls on a hard day; a count of things done
cannot. Compliance percentages are real and useful and belong on
`Growth`, where you go to review (LVTM-0020) — not in a push at 8am.

⚠️ **No denominators.** "Shown up 21 days", never "21 of 22". One `/`
turns a record into an accusation the first morning after a miss.

⚠️ **The consistency multiplier is a MEASURE, never a price.**
LVTM-0030's curve is used for display only and that ADR is *not*
implemented — no XP is scaled by it anywhere. So these lines say
"consistency", never "your effort is worth", because the second is a
claim about XP and would be false.

⚠️ **Never pair the praise with the miss.** These lines carry no failure
at all; the question bubbles below carry that, separately, which is what
LVTM-0020's paired-bubble shape is for. One bubble that both praises and
accuses teaches you to brace for the praise.

⚠️ A lens with no material is **skipped, not rendered empty** — the
comeback lens has nothing to say for someone who has never missed a day,
which is exactly when it matters least.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.economy_level import level
from core.effort import (
    best_day,
    comeback_days,
    consistency_measure,
    days_shown_up,
    first_logged_day,
    throughput_change,
    total_completions,
)

#: How many rotating lines the morning carries beyond its anchor. Two
#: keeps the bubble inside the one-phone-screen budget the Check-in
#: already measures itself against.
MAX_LENSES = 2


def morning_reflection(conn: sqlite3.Connection, today: date) -> list[str]:
    """The morning's effort lines, anchor first. Empty list when the
    database has no history at all — day one says nothing rather than
    congratulating you for existing."""
    first = first_logged_day(conn)
    if first is None:
        return []

    # ⚠️ Stated flatly, with the distance travelled beside it. An
    # earlier draft read "Level 12 — your highest yet", which is
    # TRIVIALLY true of a figure that can never fall (LVTM-0012) — it
    # sounds like news every single morning while never once being any,
    # and a daily message that overclaims is how this whole thing turns
    # into wallpaper.
    days_in = (today - first).days + 1
    lines = [f"Level {level(conn, today)} · day {days_in}."]
    lines.extend(_lenses(conn, today, first)[:MAX_LENSES])
    return lines


def _lenses(conn: sqlite3.Connection, today: date, first: date) -> list[str]:
    """Every lens that has material, most specific first.

    ⚠️ Ordered by specificity rather than rotated at random: a comeback
    or a personal best is a fact about a particular day and lands far
    harder than a running total, so when both are available the specific
    one leads."""
    out: list[str] = []

    recent = today - timedelta(days=13)
    comebacks = comeback_days(conn, recent, today)
    if comebacks:
        all_time = len(comeback_days(conn, first, today))
        out.append(
            f"You came back the day after a blank one on "
            f"{comebacks[-1].strftime('%b %-d')} — that is the {_ordinal(all_time)} time."
        )

    peak = best_day(conn, first, today)
    if peak and peak[0] >= today - timedelta(days=13):
        out.append(f"{peak[1]} things on {peak[0].strftime('%b %-d')} — your biggest day yet.")

    measure = consistency_measure(conn, today)
    if measure is not None and measure.average_percent > 0:
        names = ", ".join(measure.best_names[:3])
        out.append(
            f"Consistency {float(measure.average):.2f}× across {measure.counted} habits — "
            f"{measure.best_percent}% compounded on {names}."
        )

    throughput = throughput_change(conn, today)
    if throughput is not None and throughput.percent_change is not None:
        change = throughput.percent_change
        if change > 0:
            out.append(
                f"{float(throughput.recent_per_day):.1f} things a day this week, "
                f"up from {float(throughput.early_per_day):.1f} at the start. +{change}%."
            )

    shown = days_shown_up(conn, first, today)
    out.append(
        f"{total_completions(conn, first, today)} things done across {shown} days "
        f"since {first.strftime('%b %-d')}."
    )
    return out


def evening_reflection(conn: sqlite3.Connection, today: date) -> list[str]:
    """What you did today, named. On a day with nothing logged it points
    at the window instead of the day — never silent (silence would carry
    meaning again) and never hollow praise for a day that had none."""
    first = first_logged_day(conn)
    if first is None:
        return []

    names = [
        str(r["name"])
        for r in conn.execute(
            """
            SELECT h.name FROM habit_completion hc
            JOIN habit h ON h.id = hc.habit_id
            WHERE hc.voided_at IS NULL AND hc.completed_on = ?
            ORDER BY hc.id
            """,
            (today.isoformat(),),
        )
    ]

    if not names:
        shown = days_shown_up(conn, first, today)
        return [
            "Quiet one today.",
            f"You have still shown up {shown} days since {first.strftime('%b %-d')}. "
            "That does not un-happen.",
        ]

    shown_list = ", ".join(names[:5])
    if len(names) > 5:
        shown_list += f", and {len(names) - 5} more"
    return [
        f"You showed up. {len(names)} things today: {shown_list}.",
        f"That is {total_completions(conn, first, today)} since {first.strftime('%b %-d')}.",
    ]


def has_reflection(conn: sqlite3.Connection, today: date) -> bool:
    """⚠️ What lets the Check-in and Last Call fire on a day with nothing
    wrong. LVTM-0031 amends LVTM-0015's content test: a generic quote may
    not justify a push, but a true, specific, computed fact about your
    own effort may.

    ⚠️ The condition is simply "is there any history to reflect on". A
    day with nothing logged still has a reflection — it points at the
    window rather than the day (`evening_reflection`), which is the whole
    reason this returns True on a blank day: going silent would make
    silence carry meaning again, and that is the defect being fixed."""
    return first_logged_day(conn) is not None


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        return f"{n}th"
    return f"{n}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th') }"
