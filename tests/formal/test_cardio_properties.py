"""The cardio folds' promises (ticket 177), checked over generated Bout logs
replayed through the real `core.training` writes.

- C1. The next range never decreases.
- C2. It never moves on a Session with no qualifying Bout, and a Session
      always freezes the range the fold said it would open at.
- C3. An increment of 0 never moves.
- C4. A qualifying Bout on a finished Session moves the range by the
      increment, 5 when the Slot leaves it unset.
- C5. Completeness stays in `[0, 1]`, an exact Fraction.
- C6. A strength-only Session's Completeness equals the formula before 177,
      `min(1, logged_sets / prescribed_sets)` (replays `progression_log`'s logs).
- G1. A cardio Gain never stands without a bar, and always beats it: at or
      below its Zone, at least as long, and longer or farther (ticket 178).

"Qualifying" is stated here from the log, not read from the code: a live Bout
against the Session's frozen `prescribed_bout` lasting `min_hi` minutes at or
below its Zone.

Run:   .venv/bin/python -m pytest tests/formal/test_cardio_properties.py -q
Skill: .claude/skills/formal-verify-progression/SKILL.md
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from core.db import connect, run_migrations
from core.habits import ScheduleKind, create_habit
from core.sources import Source
from core.training.bouts import log_bout, void_bout
from core.training.cardio_gain import bar_before, is_gain_bout
from core.training.cardio_progression import next_cardio_prescription
from core.training.cardio_slots import create_cardio_slot
from core.training.completeness import habit_day_completeness
from core.training.programs import create_card, create_program
from core.training.session_log import log_set, session_detail
from core.training.sessions import finish_session, open_session, void_session
from core.training.slots import create_slot
from progression_log import History, Lifter, histories

CHECK = settings(
    max_examples=150,
    deadline=None,
    derandomize=True,
    database=None,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large],
)
ESTABLISHED = date(2026, 1, 1)
DAY0 = date(2026, 1, 5)

# Seconds, from the Session's own frozen range: below, at and past each edge.
DURATIONS = {
    "half": lambda lo, hi: lo * 30,
    "lo": lambda lo, hi: lo * 60,
    "short": lambda lo, hi: hi * 60 - 1,
    "top": lambda lo, hi: hi * 60,
    "over": lambda lo, hi: hi * 60 + 305,
}


@dataclass(frozen=True)
class BoutSpec:
    length: str
    zone_shift: int
    voided: bool


@dataclass(frozen=True)
class CardioSession:
    gap: int
    bouts: tuple[BoutSpec, ...]
    sets_logged: int
    finished: bool
    voided: bool


@dataclass(frozen=True)
class CardioHistory:
    min_lo: int
    span: int
    zone: int
    increment: int | None
    with_strength: bool
    sessions: tuple[CardioSession, ...]


bout_specs = st.builds(
    BoutSpec,
    st.sampled_from(sorted(DURATIONS)),
    st.sampled_from((-1, 0, 0, 1)),
    st.sampled_from((False, False, False, True)),
)
sessions = st.builds(
    CardioSession,
    st.integers(1, 5),
    st.lists(bout_specs, max_size=3).map(tuple),
    st.integers(0, 3),
    st.sampled_from((True, True, True, False)),
    st.sampled_from((False, False, False, False, False, False, False, True)),
)
cardio_histories = st.builds(
    CardioHistory,
    st.sampled_from((10, 20, 25)),
    st.sampled_from((0, 5, 10)),
    st.integers(2, 4),
    st.sampled_from((None, 0, 3)),
    st.booleans(),
    st.lists(sessions, min_size=1, max_size=6).map(tuple),
)


@dataclass
class Played:
    day: date
    frozen: dict
    before: dict
    after: dict
    qualifying: bool
    judged: bool


def _replay(
    history: CardioHistory, inspect: Callable[..., None] | None = None
) -> tuple[list[Played], list[Fraction], list[str]]:
    conn = connect(":memory:")
    run_migrations(conn)
    try:
        area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
        habit = create_habit(conn, area, "Gym", ScheduleKind.N_PER_WEEK, ESTABLISHED, n_per_week=3)
        program = create_program(conn, area, "Formal", today=ESTABLISHED, habit_id=habit)
        card = create_card(conn, program, "A")
        bike = conn.execute(
            "INSERT INTO exercise (slug, name, level, cues_json, images_json, kind) "
            "VALUES ('bike', 'Bike', 'beginner', '[]', '[]', 'cardio')"
        ).lastrowid
        if history.with_strength:
            lift = conn.execute(
                "INSERT INTO exercise (slug, name, level, cues_json, images_json) "
                "VALUES ('lift', 'Lift', 'beginner', '[]', '[]')"
            ).lastrowid
            create_slot(conn, card, lift, 3, 8, 10, 1000)
        slot_id = create_cardio_slot(
            conn, card, bike, history.min_lo, history.min_lo + history.span, history.zone,
            increment=history.increment,
        )
        slot = lambda: conn.execute("SELECT * FROM cardio_slot WHERE id = ?", (slot_id,)).fetchone()  # noqa: E731
        played, grades, story = [], [], [f"Slot {history}"]
        day = DAY0 - timedelta(days=1)
        for spec in history.sessions:
            day += timedelta(days=spec.gap)
            before = next_cardio_prescription(conn, slot())
            session = open_session(conn, program, day, source=Source.SCRIPT)
            pb = conn.execute(
                "SELECT * FROM prescribed_bout WHERE session_id = ?", (session,)
            ).fetchone()
            frozen = {"min_lo": pb["min_lo"], "min_hi": pb["min_hi"], "zone": pb["zone"]}
            line = [f"[{day}] open -> {frozen}"]
            for ps in [e["prescribed_set"] for e in session_detail(conn, session)["exercises"]]:
                for _ in range(spec.sets_logged):
                    log_set(conn, session, ps["id"], 10, 1000, source=Source.SCRIPT)
            qualifying = False
            for b in spec.bouts:
                seconds = DURATIONS[b.length](pb["min_lo"], pb["min_hi"])
                zone = min(5, max(1, pb["zone"] + b.zone_shift))
                bout = log_bout(conn, session, pb["id"], seconds, zone, source=Source.SCRIPT)
                line.append(f"log_bout {seconds}s z{zone}" + (" (voided)" if b.voided else ""))
                if b.voided:
                    void_bout(conn, bout, today=day)
                else:
                    qualifying |= seconds >= pb["min_hi"] * 60 and zone <= pb["zone"]
            if spec.finished:
                finish_session(conn, session, today=day)
                line.append("finish")
            if spec.voided:
                void_session(conn, session, today=day)
                line.append("void_session")
            grades.append(habit_day_completeness(conn, habit, day))
            after = next_cardio_prescription(conn, slot())
            story.append("; ".join(line) + f" -> next {after}")
            played.append(Played(day, frozen, before, after, qualifying,
                                 spec.finished and not spec.voided))
        if inspect is not None:
            inspect(conn, story)
        return played, grades, story
    finally:
        conn.close()


def _own(history: CardioHistory) -> dict:
    return {"min_lo": history.min_lo, "min_hi": history.min_lo + history.span, "zone": history.zone}


@given(cardio_histories)
@CHECK
def test_c1_c2_the_range_never_decreases_and_moves_only_on_a_qualifying_bout(history) -> None:
    played, _, story = _replay(history)
    steps = "\n  ".join(story)
    for p in played:
        assert p.frozen == p.before, f"froze {p.frozen}, the fold said {p.before}\n  {steps}"
        assert p.after["zone"] == p.before["zone"], steps
        assert p.after["min_lo"] >= p.before["min_lo"], f"range fell\n  {steps}"
        assert p.after["min_hi"] >= p.before["min_hi"], f"range fell\n  {steps}"
        if not (p.judged and p.qualifying):
            assert p.after == p.before, f"moved with no qualifying bout\n  {steps}"


@given(cardio_histories.filter(lambda h: h.increment == 0))
@CHECK
def test_c3_an_increment_of_0_never_moves(history) -> None:
    played, _, story = _replay(history)
    for p in played:
        assert p.after == _own(history), "\n  ".join(story)


@given(cardio_histories)
@CHECK
def test_c4_a_qualifying_bout_moves_the_range_by_the_increment(history) -> None:
    played, _, story = _replay(history)
    step = 5 if history.increment is None else history.increment
    for p in played:
        if p.judged and p.qualifying:
            want = {**p.frozen, "min_lo": p.frozen["min_lo"] + step,
                    "min_hi": p.frozen["min_hi"] + step}
            assert p.after == want, "\n  ".join(story)


@given(cardio_histories)
@CHECK
def test_c5_completeness_stays_in_zero_to_one(history) -> None:
    _, grades, story = _replay(history)
    for grade in grades:
        assert type(grade) is Fraction and 0 <= grade <= 1, "\n  ".join(story)


@given(histories)
@settings(CHECK, max_examples=100)
def test_c6_a_strength_only_session_grades_as_before_177(history: History) -> None:
    lifter = Lifter(history)
    try:
        for spec in history.sessions:
            played = lifter.play(spec)
            detail = session_detail(lifter.conn, played.session_id)
            before_177 = min(Fraction(1), Fraction(detail["logged_sets"], detail["prescribed_sets"]))
            graded = habit_day_completeness(lifter.conn, lifter.habit_id, played.day)
            assert graded == before_177, f"{graded} != {before_177}\n  {lifter.story()}"
    finally:
        lifter.close()


def _beats(row, bar) -> bool:
    farther = row["distance_m"] is not None and bar.distance_m is not None and row["distance_m"] > bar.distance_m
    return (row["zone"] <= bar.zone and row["duration_s"] >= bar.duration_s
            and (row["duration_s"] > bar.duration_s or farther))


def _every_gain_has_a_bar_it_beats(conn, story) -> None:
    for row in conn.execute("SELECT * FROM bout_live ORDER BY id").fetchall():
        bar = bar_before(conn, row["exercise_id"], date.fromisoformat(row["performed_on"]))
        if is_gain_bout(conn, row):
            assert bar is not None, f"bout {row['id']} is a Gain with no bar\n  " + "\n  ".join(story)
            assert _beats(row, bar), f"bout {row['id']} is a Gain over {bar}\n  " + "\n  ".join(story)


@given(cardio_histories)
@CHECK
def test_g1_a_cardio_gain_never_stands_without_a_bar(history) -> None:
    _replay(history, _every_gain_has_a_bar_it_beats)
