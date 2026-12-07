"""Generated training logs, replayed through the real `core.training` writes.

Shared by `test_progression_properties.py`. A `History` is one Slot plus a run
of Sessions. Set values are symbolic (`"hi"` reps at the `"prescribed"` load)
and are resolved against each Session's own frozen `prescribed_set` when it is
replayed, so every generated log lands around `rep_lo`/`rep_hi` and around the
load the fold actually opened at, whatever the fold decided earlier.

A `Lifter` is one fresh migrated DB that replays a History. The only writes are
`open_session`, `log_set` (with `rir`), `backfill_set` (ticket 149),
`correct_set`, `void_set` and `finish_session`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from hypothesis import strategies as st

from core.db import connect, run_migrations
from core.habits import ScheduleKind, create_habit
from core.sources import Source
from core.training.completeness import habit_day_completeness
from core.training.prescription import next_prescription
from core.training.programs import create_card, create_program
from core.training.progression import progress_for_slot, session_progression, stall
from core.training.progression_rule import format_load
from core.training.session_backfill import backfill_set
from core.training.session_correction import correct_set
from core.training.session_log import log_set, session_detail, void_set
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot, get_slot_or_raise

ESTABLISHED = date(2026, 1, 1)
DAY0 = date(2026, 1, 5)
REP_LO, REP_HI = 8, 10
EQUIPMENT = ("barbell", "machine", "body only")
BARBELL_STEP = 50

REPS = {"below": lambda lo, hi: lo - 2, "lo": lambda lo, hi: lo,
        "hi": lambda lo, hi: hi, "over": lambda lo, hi: hi + 2, "few": lambda lo, hi: 2}
LOADS = {"zero": lambda load: 0, "prescribed": lambda load: load,
         "lighter": lambda load: max(0, load - 100), "heavier": lambda load: load + 100,
         "far": lambda load: 1400}

Values = tuple[int, int, "int | None"]


@dataclass(frozen=True)
class SetSpec:
    reps: str
    load: str
    rir: int | None

    def resolve(self, rep_lo: int, rep_hi: int, load: int) -> Values:
        return (REPS[self.reps](rep_lo, rep_hi), LOADS[self.load](load), self.rir)


@dataclass(frozen=True)
class LoggedSet:
    first: SetSpec
    corrections: tuple[SetSpec, ...]
    voided: bool

    def chain(self, rx: tuple[int, int, int]) -> list[Values]:
        """The first values, then each correction that changes something."""
        out = [self.first.resolve(*rx)]
        for spec in self.corrections:
            values = spec.resolve(*rx)
            if values != out[-1]:
                out.append(values)
        return out


@dataclass(frozen=True)
class SessionSpec:
    gap: int
    sets: tuple[LoggedSet, ...]
    order: tuple[int, ...]
    finished: bool
    fix_after_finish: bool


@dataclass(frozen=True)
class History:
    equipment: str
    increment: int | None
    seed_load: int
    target_sets: int
    sessions: tuple[SessionSpec, ...]

    def step(self) -> int | None:
        """The jump size a load progression may use: the Slot's override, else
        the equipment's known step (only barbell among the generated classes)."""
        if self.increment is not None:
            return self.increment
        return BARBELL_STEP if self.equipment == "barbell" else None


set_specs = st.builds(
    SetSpec,
    reps=st.sampled_from(("below", "lo", "hi", "hi", "hi", "over", "few")),
    load=st.sampled_from(("zero", "prescribed", "prescribed", "lighter", "heavier", "far")),
    rir=st.sampled_from((None, 0, 1, 2, 3)),
)
logged_sets = st.builds(
    LoggedSet,
    first=set_specs,
    corrections=st.lists(set_specs, max_size=2).map(tuple),
    voided=st.sampled_from((False, False, False, True)),
)


@st.composite
def session_specs(draw: st.DrawFn) -> SessionSpec:
    sets = tuple(draw(st.lists(logged_sets, min_size=1, max_size=4)))
    return SessionSpec(
        gap=draw(st.integers(min_value=1, max_value=9)),
        sets=sets,
        order=tuple(draw(st.permutations(range(len(sets))))),
        finished=draw(st.sampled_from((True, True, True, False))),
        fix_after_finish=draw(st.booleans()),
    )


histories = st.builds(
    History,
    equipment=st.sampled_from(EQUIPMENT),
    increment=st.sampled_from((None, None, 25, 100)),
    seed_load=st.sampled_from((0, 0, 400, 1000)),
    target_sets=st.integers(min_value=1, max_value=3),
    sessions=st.lists(session_specs(), min_size=1, max_size=8).map(tuple),
)


@dataclass
class Played:
    """One replayed Session: its frozen prescription and its final live sets."""
    session_id: int
    day: date
    rx: tuple[int, int, int]
    live: list[Values]
    finished: bool


def _fmt(values: Values) -> str:
    reps, load, rir = values
    return f"{reps} reps @ {format_load(load)}" + ("" if rir is None else f" rir {rir}")


@dataclass
class Lifter:
    """One fresh DB replaying a History. `right_first` logs every set at its
    final corrected values with no `correct_set`; `reorder` logs each
    Session's sets in the drawn permutation. `backfill` finishes a Session
    first and adds its later half of the log-order sets with `backfill_set`
    (a Session with one set backfills it), so each Session's set numbers match
    a straight log."""
    history: History
    right_first: bool = False
    reorder: bool = False
    backfill: bool = False
    played: list[Played] = field(default_factory=list)
    steps: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        h = self.history
        self.conn = connect(":memory:")
        run_migrations(self.conn)
        area = self.conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
        exercise = self.conn.execute(
            "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
            "VALUES ('formal_lift', 'Formal Lift', ?, 'beginner', '[]', '[]')",
            (h.equipment,),
        ).lastrowid
        self.conn.commit()
        self.habit_id = create_habit(
            self.conn, area, "Gym", ScheduleKind.N_PER_WEEK, ESTABLISHED, n_per_week=3
        )
        self.program_id = create_program(
            self.conn, area, "Formal", today=ESTABLISHED, habit_id=self.habit_id
        )
        card = create_card(self.conn, self.program_id, "Card A")
        self.slot_id = create_slot(
            self.conn, card, exercise, h.target_sets, REP_LO, REP_HI, h.seed_load,
            increment=h.increment,
        )
        self.day = DAY0 - timedelta(days=1)
        self.steps.append(
            f"Slot: {h.equipment}, increment {h.increment}, seed {h.target_sets} x "
            f"{REP_LO}-{REP_HI} @ {format_load(h.seed_load)}"
        )

    def close(self) -> None:
        self.conn.close()

    def play(self, spec: SessionSpec) -> Played:
        self.day += timedelta(days=spec.gap)
        session_id = open_session(self.conn, self.program_id, self.day, source=Source.SCRIPT)
        ps = session_detail(self.conn, session_id)["exercises"][0]["prescribed_set"]
        rx = (ps["rep_lo"], ps["rep_hi"], ps["load"])
        line = [f"[{self.day}] open_session -> {ps['target_sets']} x {rx[0]}-{rx[1]} "
                f"@ {format_load(rx[2])}"]
        chains = [s.chain(rx) for s in spec.sets]
        ids: dict[int, int] = {}
        sequence = list(spec.order if self.reorder else range(len(spec.sets)))
        late = set(sequence[len(sequence) // 2:]) if self.backfill and spec.finished else set()
        for i in (i for i in sequence if i not in late):
            ids[i] = self._write(session_id, ps["id"], chains[i], i, line, backfill=False)
        finished = spec.finished and (spec.fix_after_finish or bool(late))
        if finished:
            self._finish(session_id, line)
        for i in (i for i in sequence if i in late):
            ids[i] = self._write(session_id, ps["id"], chains[i], i, line, backfill=True)
        for i, logged in enumerate(spec.sets):
            for values in [] if self.right_first else chains[i][1:]:
                reps, load, rir = values
                ids[i] = correct_set(self.conn, session_id, ids[i], reps=reps, load=load,
                                     rir=rir, today=self.day, source=Source.SCRIPT)
                line.append(f"correct_set #{i + 1} -> {_fmt(values)}")
            if logged.voided:
                void_set(self.conn, session_id, ids[i], today=self.day)
                line.append(f"void_set #{i + 1}")
        if spec.finished and not finished:
            self._finish(session_id, line)
        self.steps.append("; ".join(line))
        live = [chains[i][-1] for i, s in enumerate(spec.sets) if not s.voided]
        played = Played(session_id, self.day, rx, live, spec.finished)
        self.played.append(played)
        return played

    def _write(self, session_id: int, ps_id: int, chain: list[Values], i: int,
               line: list[str], *, backfill: bool) -> int:
        values = chain[-1] if self.right_first else chain[0]
        reps, load, rir = values
        if backfill:
            line.append(f"backfill_set #{i + 1} {_fmt(values)}")
            return backfill_set(self.conn, session_id, ps_id, reps, load, rir=rir,
                                source=Source.SCRIPT, today=self.day)
        line.append(f"log_set #{i + 1} {_fmt(values)}")
        return log_set(self.conn, session_id, ps_id, reps, load, source=Source.SCRIPT, rir=rir)

    def _finish(self, session_id: int, line: list[str]) -> None:
        finish_session(self.conn, session_id, today=self.day)
        line.append("finish_session")

    def next_rx(self) -> dict:
        return next_prescription(self.conn, get_slot_or_raise(self.conn, self.slot_id))

    def folds(self) -> dict:
        """Every fold read a correction or a reorder must leave unchanged."""
        return {
            "progress_for_slot": progress_for_slot(self.conn, self.slot_id),
            "stall": stall(self.conn, self.slot_id),
            "next_prescription": self.next_rx(),
            "session_progression": [
                session_progression(self.conn, p.session_id) for p in self.played
            ],
            "completeness": [
                habit_day_completeness(self.conn, self.habit_id, p.day) for p in self.played
            ],
        }

    def story(self) -> str:
        return "\n  ".join(self.steps)


def session(gap: int, *sets: tuple[str, str, int | None]) -> SessionSpec:
    """A finished Session of uncorrected sets logged in order, for pinned examples."""
    logged = tuple(LoggedSet(SetSpec(*s), (), False) for s in sets)
    return SessionSpec(gap, logged, tuple(range(len(logged))), True, False)


_BW = ("hi", "zero", None)
# A weighted dip: bodyweight sets with a 2.5 lb belt increment, then past the window.
BODYWEIGHT_BELT = History("body only", 25, 0, 2, (session(1, _BW, _BW), session(20, _BW, _BW)))
# 139 D3: a Slot still at 0 past the window, lifted at 140 lb.
ZERO_PAST_WINDOW = History(
    "barbell", None, 0, 1, (session(1, ("below", "zero", None)), session(20, ("hi", "far", 3)))
)
# 139's live leg curl: "pick your weight", then 12 reps at 10 lb and at 140 lb.
LIVE_LEG_CURL = History(
    "machine", None, 0, 2, (session(1, ("over", "heavier", None), ("over", "far", None)),)
)
# 143's finding, fixed by 146: 100 lb settled, then past the window both sets at
# rep_hi on 90 lb. The jump must build on 90, never on the planned 100.
LIGHTER_PAST_WINDOW = History(
    "barbell", None, 1000, 2,
    (session(1, ("hi", "prescribed", 1), ("hi", "prescribed", 1)),
     session(20, ("hi", "lighter", 1), ("hi", "lighter", 1))),
)
