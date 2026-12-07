"""A cardio Slot's Completeness unit (ticket 177 D3; LVTM-0043, LVTM-0034's
twin): each frozen `prescribed_bout` of a Session is one unit, earned as
`min(1, minutes logged against it / min_lo)`.

Only Bouts logged against the Session's own `prescribed_bout`s count. A
standalone Bout has no `prescribed_bout_id`, so it never reaches a Session's
grade (a ten-minute walk must not keep a gym streak alive). Minutes are an
exact `Fraction` of seconds; there is no float here. `min_lo > 0` is a CHECK
on `prescribed_bout`, so the division is always defined.
"""
from __future__ import annotations

import sqlite3
from fractions import Fraction


def session_cardio_units(conn: sqlite3.Connection, session_id: int) -> tuple[int, Fraction]:
    """`(prescribed Bouts, units earned)` for one Session."""
    rows = conn.execute(
        "SELECT pb.min_lo, COALESCE(SUM(b.duration_s), 0) AS seconds "
        "FROM prescribed_bout pb LEFT JOIN bout_live b ON b.prescribed_bout_id = pb.id "
        "WHERE pb.session_id = ? GROUP BY pb.id",
        (session_id,),
    ).fetchall()
    earned = sum(
        (min(Fraction(1), Fraction(row["seconds"], row["min_lo"] * 60)) for row in rows),
        Fraction(0),
    )
    return len(rows), earned
