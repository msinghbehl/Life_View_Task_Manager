"""Coverage, audited (ticket 110; LVTM-0035) -- the real, `window`-
parameterised surface over `core.training.coverage`'s shared constants: a fold
over **actually logged** sets (never the Program's unexecuted
prescription), classified against an editable volume band, plus a
never-writes swap suggestion.

Split from `core/training/coverage.py` to stay under this project's ~300-line
convention (CLAUDE.md), mirroring `core/training/programs.py`/`core/training/slots.py`'s
own split for the identical reason -- see that module's docstring for
why its own `weekly_coverage`/`audit_program` (112a's seed-quality check)
stay there unchanged rather than merging into this file.

## Four states, not three (the MEV-is-a-target correction)

`audit_coverage` classifies a banded muscle into one of four states, per
the ticket's own fold definition -- **below MV** / **MV..MEV
("maintaining, not growing")** / **MEV..MAV (in band)** / **above MAV**.
This is a deliberate widening of 112a's three-state `audit_program`
(`below_mev`/`in_band`/`above_mav`): ticket 112's own corrected
regression test already established that MEV is a target the seed grows
*into*, never a gate it must clear on day one, so a muscle sitting
between MV and MEV is reported as a legitimate "maintaining" state, not a
shortfall.

## The band is editable, and -- deliberately, given this ticket's file
## ownership -- not migration-backed

⚠️ **No migration is added by this ticket** (migrations are explicitly
out of scope for this worker -- owned by a concurrent ticket on this
branch). `set_band`/`get_band` below therefore hold an override as a
plain **in-process module dict**, not a DB column: it survives for the
life of the running server (LVTM-0005's one always-on VPS process) but
not a restart. This still satisfies LVTM-0024's actual test -- `mark(day)`
reads nothing in this module at all, so there is nothing here for a
version side-table to protect, and none is added. A future ticket that
wants the override to survive a restart owes it one real migration
(a plain column, per LVTM-0024, never versioned) plus swapping this
module dict for a table read; nothing about today's call shape would
need to change.

All Fraction arithmetic throughout -- never a float -- matching
`core.versions`'s own rule for any derived figure this system treats as
authoritative. `api_routes/training_coverage.py` converts to `float`
only at the HTTP boundary.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from fractions import Fraction

from core.training.coverage import BANDED_MUSCLES, MAV, MEV, MV, ROLE_WEIGHT
from core.training.equipment import filter_available
from core.training.exercises import MUSCLES
from core.training.programs import get_program_or_raise

# `window` is a mode switch (LVTM-0018), never a different widget/endpoint
# -- this is the one dict both `logged_coverage` and
# `api_routes/training_coverage.py` read, so "7d" and "30d" can only ever
# mean one thing, resolved by one code path.
WINDOW_DAYS: dict[str, int] = {"7d": 7, "30d": 30}


def window_range(today: date, window: str) -> tuple[date, date]:
    """`(since, until)` inclusive on both ends -- `until` is always
    `today`. Raises for anything off `WINDOW_DAYS`'s two legal values,
    the same "refuse, don't guess" treatment `core.training.exercises.
    list_live_exercises` gives an off-list `muscle`/`equipment`."""
    try:
        days = WINDOW_DAYS[window]
    except KeyError:
        raise ValueError(
            f"window must be one of {sorted(WINDOW_DAYS)}, got {window!r}"
        ) from None
    return today - timedelta(days=days - 1), today


def logged_coverage(
    conn: sqlite3.Connection, program_id: int, *, window: str, today: date
) -> dict[str, Fraction]:
    """Weekly-equivalent sets per muscle, folded over `program_id`'s
    actually logged sets within `window` -- the ticket 110 fold:

        coverage(window) = over finished Sessions' logged sets,
                            grouped by the exercise's muscles,
                            primary -> 1.0, secondary -> 0.5

    Three things are excluded by construction, each load-bearing for a
    specific test:

    - **Voided sets never count** -- reads `logged_set_live`
      (`WHERE voided_at IS NULL`), never the base `logged_set` table.
      *Mutant: swap `logged_set_live` for `logged_set` and a voided set
      counts again.*
    - **An unfinished Session never counts** -- `s.finished_at IS NOT
      NULL` in the join's own WHERE clause, not a post-hoc filter.
    - **A voided (soft-deleted) Session never counts** -- reads
      `session_live`, never the base `session` table, mirroring the
      voided-set guard one join over.

    Every `BANDED_MUSCLES` entry starts at `Fraction(0)` so a muscle
    nothing in the window trained still reads 0 and is listed, never
    silently absent (112a's same argument, carried forward: a missing
    row helps nobody). Any other muscle the window actually trained
    (a support muscle) is also present, at its real folded value --
    nothing here is ever hidden, only left unbanded.
    """
    get_program_or_raise(conn, program_id)
    since, until = window_range(today, window)

    totals: dict[str, Fraction] = {muscle: Fraction(0) for muscle in BANDED_MUSCLES}
    rows = conn.execute(
        "SELECT em.muscle AS muscle, em.role AS role, COUNT(*) AS n "
        "FROM logged_set_live ls "
        "JOIN session_live s ON s.id = ls.session_id "
        "JOIN prescribed_set ps ON ps.id = ls.prescribed_set_id "
        "JOIN exercise_muscle em ON em.exercise_id = ps.exercise_id "
        "WHERE s.program_id = ? AND s.finished_at IS NOT NULL "
        "AND s.occurred_on BETWEEN ? AND ? "
        "GROUP BY em.muscle, em.role",
        (program_id, since.isoformat(), until.isoformat()),
    ).fetchall()
    for row in rows:
        weight = ROLE_WEIGHT[row["role"]]
        totals[row["muscle"]] = totals.get(row["muscle"], Fraction(0)) + Fraction(row["n"]) * weight
    return totals


def days_since(conn: sqlite3.Connection, program_id: int, *, today: date) -> dict[str, int]:
    """Whole days from each muscle's last logged set to `today` (ticket 158 D2).

    The same set `logged_coverage` reads (this Program, finished, live Session,
    live set), but **not windowed** -- the window bounds volume, not recency
    (LVTM-0018) -- and **primary only**: a secondary role is half a *set* by
    convention (ADR 0035), and counting it as a whole trained day would let
    every pressing day reset the triceps to 0. A muscle never trained as a
    primary is absent; callers read that as "never". A fold on every read.
    """
    get_program_or_raise(conn, program_id)
    rows = conn.execute(
        "SELECT em.muscle AS muscle, MAX(s.occurred_on) AS last_on "
        "FROM logged_set_live ls "
        "JOIN session_live s ON s.id = ls.session_id "
        "JOIN prescribed_set ps ON ps.id = ls.prescribed_set_id "
        "JOIN exercise_muscle em ON em.exercise_id = ps.exercise_id "
        "WHERE s.program_id = ? AND s.finished_at IS NOT NULL AND em.role = 'primary' "
        "GROUP BY em.muscle",
        (program_id,),
    ).fetchall()
    return {row["muscle"]: (today - date.fromisoformat(row["last_on"])).days for row in rows}


# ⚠️ In-process only -- see this module's own docstring section on why no
# migration backs this. Keyed by muscle; a muscle with no entry here uses
# the seeded `MV`/`MEV`/`MAV` untouched. `reset_band` exists purely so
# tests can undo a `set_band` call without leaking state into the next
# test (this dict is module-level, i.e. process-wide).
_band_overrides: dict[str, dict[str, int]] = {}


def get_band(muscle: str) -> dict[str, int]:
    """The effective `{"mv", "mev", "mav"}` band for `muscle` -- the
    seeded default, overridden per-field by any prior `set_band` call.
    Raises for a muscle outside `BANDED_MUSCLES`; an unbanded (support)
    muscle has no band to look up, by design."""
    if muscle not in BANDED_MUSCLES:
        raise ValueError(f"{muscle!r} is not a banded muscle: {sorted(BANDED_MUSCLES)}")
    return {"mv": MV, "mev": MEV, "mav": MAV, **_band_overrides.get(muscle, {})}


def merged_band(
    current: dict[str, int], *, mv: int | None, mev: int | None, mav: int | None, what: str
) -> dict[str, int]:
    """`current` with the given landmarks replaced. ⚠️ **Refuses a write that
    would change nothing** (CLAUDE.md: "a write that changes nothing must
    never answer ok") -- at least one of `mv`/`mev`/`mav` must be supplied.
    Each must be a non-negative int, and the result must still satisfy
    `mv <= mev <= mav`, checked against the value this edit would leave in
    place for any field left unspecified, never just the field(s) passed."""
    if mv is None and mev is None and mav is None:
        raise ValueError("a band edit requires at least one of mv/mev/mav")
    given = {"mv": mv, "mev": mev, "mav": mav}
    for label, value in given.items():
        if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
            raise ValueError(f"{label} must be a non-negative int, got {value!r}")
    updated = {label: current[label] if value is None else value for label, value in given.items()}
    if not (updated["mv"] <= updated["mev"] <= updated["mav"]):
        raise ValueError(f"band must satisfy mv <= mev <= mav, got {updated} for {what!r}")
    return updated


def set_band(
    muscle: str, *, mv: int | None = None, mev: int | None = None, mav: int | None = None
) -> None:
    """Edit one or more of `muscle`'s band landmarks, as `merged_band` allows."""
    if muscle not in BANDED_MUSCLES:
        raise ValueError(f"{muscle!r} is not a banded muscle: {sorted(BANDED_MUSCLES)}")
    _band_overrides[muscle] = merged_band(get_band(muscle), mv=mv, mev=mev, mav=mav, what=muscle)


def reset_band(muscle: str | None = None) -> None:
    """Clear a `set_band` override -- one muscle, or (with no argument)
    every override. Test-only in practice (there is no HTTP route onto
    this), but kept a real function rather than a test fixture reaching
    into `_band_overrides` directly."""
    if muscle is None:
        _band_overrides.clear()
    else:
        _band_overrides.pop(muscle, None)


def band_status(band: dict[str, int], value: Fraction) -> str:
    """`"below_mv"` / `"maintaining"` / `"in_band"` / `"above_mav"` against `band`."""
    if value < band["mv"]:
        return "below_mv"
    if value < band["mev"]:
        return "maintaining"
    if value <= band["mav"]:
        return "in_band"
    return "above_mav"


def _classify(muscle: str, weekly_sets: Fraction) -> str:
    """One of `band_status`'s four states for a banded muscle, `"unbanded"`
    for everything else -- the four states this ticket's own fold defines
    (the MEV-is-a-target correction over 112a's three-state
    `core.training.coverage.audit_program`)."""
    if muscle not in BANDED_MUSCLES:
        return "unbanded"
    return band_status(get_band(muscle), weekly_sets)


def audit_coverage(
    conn: sqlite3.Connection, program_id: int, *, window: str, today: date
) -> dict[str, dict[str, object]]:
    """`logged_coverage`, classified against the (possibly edited) band.
    Each entry is `{"weekly_sets": Fraction, "status": ..., "band":
    {"mv", "mev", "mav"} | None}` -- `band` is `None` for an unbanded
    (support) muscle, which is never scored, only reported."""
    totals = logged_coverage(conn, program_id, window=window, today=today)
    result: dict[str, dict[str, object]] = {}
    for muscle, weekly_sets in totals.items():
        status = _classify(muscle, weekly_sets)
        result[muscle] = {
            "weekly_sets": weekly_sets,
            "status": status,
            "band": get_band(muscle) if muscle in BANDED_MUSCLES else None,
        }
    return result


def suggest_swap(
    conn: sqlite3.Connection, muscle: str, *, limit: int = 5
) -> list[sqlite3.Row]:
    """Exercises that would close a shortfall in `muscle`: live Exercise
    rows whose **primary** muscle is `muscle` (never a secondary --
    ADR 0035's swap is meant to move the needle, not add another 0.5),
    filtered to what `core.training.equipment`'s inventory currently marks
    available. Strength rows only: the dataset tags cardio `quadriceps`
    (ticket 175). ⚠️ **Read-only, always** -- this is the one boundary
    LVTM-0035 draws in ink: the band may *offer* a swap, it may never
    *apply* one. Nothing here writes a row; callers (the HTTP route, the
    Area-page panel) must never let this function's result reach a
    Program/Card/Slot write path directly."""
    if muscle not in MUSCLES:
        raise ValueError(f"muscle {muscle!r} is not one of {sorted(MUSCLES)}")
    candidates = conn.execute(
        "SELECT exercise_live.* FROM exercise_live "
        "JOIN exercise_muscle ON exercise_muscle.exercise_id = exercise_live.id "
        "WHERE exercise_muscle.muscle = ? AND exercise_muscle.role = 'primary' "
        "AND exercise_live.kind = 'strength' "
        "ORDER BY exercise_live.id",
        (muscle,),
    ).fetchall()
    return filter_available(conn, candidates)[:limit]
