"""The progression fold's promises (tickets 129, 139, 140, 144), checked over
generated training logs replayed through the real `core.training` writes.

The fold decides the weight the next Session opens at. Each property below is
one sentence a lifter could check by hand. The generated logs (see
`progression_log.py`) span the 14-day calibration window, include load 0
(both "pick your weight" and bodyweight), and land reps around `rep_lo`/
`rep_hi`.

- P1. A jump is from the load every set was lifted at (ticket 146).
- P2. Calibration never jumps.
- P3. A correction equals logging it right.
- P4. The hardest set decides effort, so set order never matters.
- P5. A set backfilled after Finish equals one logged before it (ticket 149).

Run:   .venv/bin/python -m pytest tests/formal/test_progression_properties.py -q
Skill: .claude/skills/formal-verify-progression/SKILL.md
"""
from __future__ import annotations

from datetime import timedelta

from hypothesis import HealthCheck, example, given, settings

from core.training.calibration import CALIBRATION_DAYS
from progression_log import (
    BODYWEIGHT_BELT,
    LIGHTER_PAST_WINDOW,
    LIVE_LEG_CURL,
    ZERO_PAST_WINDOW,
    History,
    Lifter,
    Played,
    histories,
)

CHECK = settings(
    max_examples=150,
    deadline=None,
    derandomize=True,
    database=None,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large],
)
# Two DBs per example and a fold read after every Session.
CHECK_PAIR = settings(CHECK, max_examples=100)


def _judged_points(history: History):
    """Replay `history` as logged and yield after every finished Session, the
    point at which that Session becomes the one the next prescription reads."""
    lifter = Lifter(history)
    try:
        for spec in history.sessions:
            played = lifter.play(spec)
            if played.finished:
                yield lifter, played
    finally:
        lifter.close()


def _inside_window(lifter: Lifter, judged: Played) -> bool:
    """139 D1, from the generated log rather than the code: the window opens at
    the earliest finished Session with a live set, or at the judged one."""
    starts = [p.day for p in lifter.played if p.finished and p.live]
    start = min(starts, default=judged.day)
    return judged.day < start + timedelta(days=CALIBRATION_DAYS)


def _fail(lifter: Lifter, claim: str, nxt: dict) -> str:
    return (f"{claim}\nnext_prescription -> {nxt}\nSteps:\n  {lifter.story()}")


def _is_jump(nxt_load: int, judged: Played) -> bool:
    """A next load nobody lifted in the judged Session and nobody prescribed."""
    lifted = [load for _, load, _ in judged.live]
    return nxt_load not in lifted and nxt_load != judged.rx[2]


@given(histories)
@example(BODYWEIGHT_BELT)
@example(ZERO_PAST_WINDOW)
@example(LIGHTER_PAST_WINDOW)
@CHECK
def test_p1_a_jump_is_from_the_load_every_set_was_lifted_at(history: History) -> None:
    """If the next load is a number nobody lifted or was prescribed, it is one
    or two of the Slot's increments above the load every live set reached: the
    lightest set above 0, or 0 when every set was at bodyweight (ticket 146,
    the user's rule: 140 planned, 120 lifted at the top of the range -> 125)."""
    for lifter, judged in _judged_points(history):
        nxt = lifter.next_rx()
        if not _is_jump(nxt["load"], judged):
            continue
        lifted = [load for _, load, _ in judged.live]
        positive = [load for load in lifted if load > 0]
        base = min(positive) if positive else 0
        step = history.step()
        assert lifted and step is not None and nxt["load"] - base in (step, 2 * step), (
            _fail(lifter, f"jumped from {base} with lifted loads {lifted}", nxt)
        )


@given(histories)
@example(BODYWEIGHT_BELT)
@example(LIVE_LEG_CURL)
@CHECK
def test_p2_calibration_never_jumps(history: History) -> None:
    """Inside an exercise's 14-day window the next load is one the judged
    Session lifted (its prescribed load when nothing live was logged), and the
    rep range is unchanged. A bodyweight Session opens next at bodyweight."""
    for lifter, judged in _judged_points(history):
        if not _inside_window(lifter, judged):
            continue
        nxt = lifter.next_rx()
        lifted = [load for _, load, _ in judged.live]
        settled = nxt["load"] in lifted if lifted else nxt["load"] == judged.rx[2]
        same_range = (nxt["rep_lo"], nxt["rep_hi"]) == judged.rx[:2]
        assert settled and same_range, _fail(
            lifter, f"calibration session lifting {lifted} did not settle", nxt
        )


def _lockstep(history: History, other: Lifter, normalise) -> None:
    """Replay `history` as logged beside `other`, and after every Session
    require the two DBs' folds to read the same."""
    logged = Lifter(history)
    try:
        for spec in history.sessions:
            logged.play(spec)
            other.play(spec)
            a, b = normalise(logged.folds()), normalise(other.folds())
            diff = next((k for k in a if a[k] != b[k]), None)
            assert diff is None, (
                f"{diff} differs:\n  as logged: {a[diff]}\n  other:     {b[diff]}\n"
                f"Steps as logged:\n  {logged.story()}\nSteps other:\n  {other.story()}"
            )
    finally:
        logged.close()
        other.close()


@given(histories)
@CHECK_PAIR
def test_p3_a_correction_equals_logging_it_right(history: History) -> None:
    """Logging sets then `correct_set`-ing them (before the next Session opens)
    gives the same progression, stall, next prescription and Completeness as
    a fresh DB where each set was logged at its corrected values."""
    _lockstep(history, Lifter(history, right_first=True), lambda folds: folds)


def _verdict(row: dict) -> dict:
    """A verdict without the parts that only echo log order."""
    kept = {k: v for k, v in row.items() if k not in ("basis", "summary")}
    return {**kept, "reps": sorted(row["basis"]["reps"]), "rir": row["basis"]["rir"]}


def _unordered(folds: dict) -> dict:
    return {
        **folds,
        "progress_for_slot": _verdict(folds["progress_for_slot"]),
        "session_progression": [
            [_verdict(row) for row in s["exercises"]] for s in folds["session_progression"]
        ],
    }


@given(histories)
@CHECK_PAIR
def test_p4_the_hardest_set_decides_so_order_never_matters(history: History) -> None:
    """Logging a Session's sets in any order gives the same verdict, next
    prescription, stall and Completeness: effort is the hardest live set's."""
    _lockstep(history, Lifter(history, reorder=True), _unordered)


@given(histories)
@CHECK_PAIR
def test_p5_a_backfilled_set_equals_one_logged_before_finish(history: History) -> None:
    """Finishing a Session and then adding its later sets with `backfill_set`
    gives the same progression, stall, next prescription and Completeness as
    logging every set before Finish (ticket 149: a Backfill completes the past,
    it never changes what the fold reads)."""
    _lockstep(history, Lifter(history, backfill=True), lambda folds: folds)
