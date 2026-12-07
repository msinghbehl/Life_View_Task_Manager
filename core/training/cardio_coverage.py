"""The cardio Coverage row (ticket 178 D3; LVTM-0035's band, LVTM-0043).

```
minutes(bout)  = duration_s / 60, x2 in Zone 4-5 (vigorous counts double)
logged(window) = sum over live Bouts in the window, standalone or in a
                 finished, live Session of the Program, scaled to a week
                 (x 7 / window days)
planned        = sum over live cardio Slots of min_lo x the Card's weekly
                 frequency, x2 at Zone 4+
```

The band is WHO 2020's 150-300 minutes, held as `{mv, mev, mav}` with
`mv == mev` so the muscles' `band_status` classifies it in the same words
(`maintaining` is unreachable until an override separates them). Like the
muscle bands it is in-process and overridable (`set_cardio_band`). Exact
`Fraction`s throughout; the HTTP boundary converts.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from fractions import Fraction

from core.training.cardio_slots import live_cardio_slots_for_card
from core.training.coverage import _card_weekly_frequency
from core.training.coverage_logged import WINDOW_DAYS, band_status, merged_band, window_range
from core.training.programs import get_program_or_raise, live_cards_for_program

CARDIO_BAND = {"mv": 150, "mev": 150, "mav": 300}
CARDIO_BAND_SOURCE = "WHO 2020: 150–300 min moderate a week; vigorous counts double"
VIGOROUS_ZONE = 4

_override: dict[str, int] = {}


def _weight(zone: int) -> int:
    return 2 if zone >= VIGOROUS_ZONE else 1


def logged_cardio_minutes(
    conn: sqlite3.Connection, program_id: int, *, window: str, today: date
) -> Fraction:
    get_program_or_raise(conn, program_id)
    since, until = window_range(today, window)
    rows = conn.execute(
        "SELECT b.duration_s, b.zone FROM bout_live b LEFT JOIN session_live s ON s.id = b.session_id "
        "WHERE b.performed_on BETWEEN ? AND ? AND (b.session_id IS NULL "
        "OR (s.program_id = ? AND s.finished_at IS NOT NULL))",
        (since.isoformat(), until.isoformat(), program_id),
    ).fetchall()
    total = sum((Fraction(r["duration_s"] * _weight(r["zone"]), 60) for r in rows), Fraction(0))
    return total * 7 / WINDOW_DAYS[window]


def days_since_cardio(conn: sqlite3.Connection, program_id: int, *, today: date) -> int | None:
    """Whole days since the last Bout the logged row counts, unwindowed."""
    row = conn.execute(
        "SELECT MAX(b.performed_on) AS last_on FROM bout_live b "
        "LEFT JOIN session_live s ON s.id = b.session_id "
        "WHERE b.session_id IS NULL OR (s.program_id = ? AND s.finished_at IS NOT NULL)",
        (program_id,),
    ).fetchone()
    return None if row["last_on"] is None else (today - date.fromisoformat(row["last_on"])).days


def planned_cardio_minutes(conn: sqlite3.Connection, program_id: int, *, today: date) -> Fraction:
    program = get_program_or_raise(conn, program_id)
    cards = live_cards_for_program(conn, program_id)
    frequency = _card_weekly_frequency(conn, program, len(cards), today=today)
    return sum(
        (
            slot["min_lo"] * _weight(slot["zone"]) * frequency
            for card in cards
            for slot in live_cardio_slots_for_card(conn, card["id"])
        ),
        Fraction(0),
    )


def get_cardio_band() -> dict[str, int]:
    return {**CARDIO_BAND, **_override}


def set_cardio_band(*, mv: int | None = None, mev: int | None = None, mav: int | None = None) -> None:
    """Override the band, with `coverage_logged.set_band`'s refusals."""
    _override.update(merged_band(get_cardio_band(), mv=mv, mev=mev, mav=mav, what="cardio"))


def reset_cardio_band() -> None:
    _override.clear()


def _row(minutes: Fraction) -> dict[str, object]:
    band = get_cardio_band()
    return {"weekly_minutes": minutes, "status": band_status(band, minutes), "band": band,
            "source": CARDIO_BAND_SOURCE}


def audit_logged_cardio(
    conn: sqlite3.Connection, program_id: int, *, window: str, today: date
) -> dict[str, object]:
    return _row(logged_cardio_minutes(conn, program_id, window=window, today=today))


def audit_cardio(conn: sqlite3.Connection, program_id: int, *, today: date) -> dict[str, object]:
    """The Program audit's cardio row: the planned minutes, classified."""
    return _row(planned_cardio_minutes(conn, program_id, today=today))
