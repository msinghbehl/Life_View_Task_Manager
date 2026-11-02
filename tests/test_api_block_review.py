"""`GET /programs/{id}/block-review`, `POST .../generate`, `POST
.../apply` -- ticket 113's HTTP surface (`api_routes
/training_block_review.py`). Fixtures mirror `tests/test_block_review.py`'s
own conventions (same core-level setup for the weight Goal/calorie
Allowance/Sessions), since this file exercises the SAME `core` modules
through HTTP rather than re-deriving a different fixture shape.

Each mutation named in a test's docstring was hand-applied against the
route module, confirmed to make that test fail, then reverted -- see
this worker's final report for the observed failure text.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from api import app as fastapi_app
from api_routes.deps import get_model_caller
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.entries import create_entry
from core.goal_readings import add_reading
from core.goals import GoalKind, MeasureKind, create_goal
from core.training.programs import create_card, create_program
from core.training.session_log import log_set, session_detail, set_rir
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot, get_slot_or_raise
from core.sources import Source
from core.units import Unit

_exercise_slug_counter = 0


class _CountingModel:
    """A `ModelCaller` stub recording every prompt it was called with --
    `api_routes.deps.get_model_caller`'s own override point."""

    def __init__(self, reply: str = "Solid block overall.") -> None:
        self.calls: list[str] = []
        self._reply = reply

    def __call__(self, prompt: str) -> str:
        self.calls.append(prompt)
        return self._reply


def _use_model(model: _CountingModel) -> None:
    fastapi_app.dependency_overrides[get_model_caller] = lambda: model


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _make_exercise(conn: sqlite3.Connection, *, equipment: str | None = "barbell") -> int:
    global _exercise_slug_counter
    _exercise_slug_counter += 1
    slug = f"abr_exercise_{_exercise_slug_counter}"
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
        "VALUES (?, ?, ?, 'beginner', '[]', '[]')",
        (slug, slug.replace("_", " ").title(), equipment),
    )
    conn.commit()
    return cursor.lastrowid


def _program_with_slot(
    conn: sqlite3.Connection, *, rep_lo: int = 8, rep_hi: int = 10, load: int = 1000
) -> tuple[int, int]:
    exercise_id = _make_exercise(conn)
    program_id = create_program(conn, _area_id(conn), "API Block Review Program", today=date(2020, 1, 1))
    card_id = create_card(conn, program_id, "Card A")
    slot_id = create_slot(conn, card_id, exercise_id, 3, rep_lo, rep_hi, load)
    return program_id, slot_id


def _run_session(
    conn: sqlite3.Connection,
    program_id: int,
    occurred_on: date,
    *,
    sets: list[int],
    rir: int | None = None,
) -> None:
    session_id = open_session(conn, program_id, occurred_on, source=Source.SCRIPT)
    ps = session_detail(conn, session_id)["exercises"][0]["prescribed_set"]
    for reps in sets:
        log_set(conn, session_id, ps["id"], reps, ps["load"], source=Source.SCRIPT)
    if rir is not None:
        set_rir(conn, session_id, ps["id"], rir)
    finish_session(conn, session_id, today=date(2030, 1, 1))


def _weight_goal(conn: sqlite3.Connection) -> int:
    return create_goal(
        conn,
        _area_id(conn),
        "Reach target weight",
        GoalKind.OPEN_ENDED,
        unit=Unit.POUNDS,
        measure_kind=MeasureKind.LEVEL,
        start_value=2150,
        target_value=2000,
    )


def _add_weight_readings(conn: sqlite3.Connection, goal_id: int, start: date, count: int) -> None:
    for i in range(count):
        add_reading(
            conn, goal_id, 2150 - i, start.fromordinal(start.toordinal() + i), date(2030, 1, 1),
            source=Source.SCRIPT,
        )


def _calorie_allowance(conn: sqlite3.Connection) -> int:
    return create_allowance(
        conn, _area_id(conn), "Calories", Direction.CAP, AllowancePeriod.DAY, Unit.CALORIES,
        250000, date(2020, 1, 1),
    )


def _log_calorie_days(conn: sqlite3.Connection, allowance_id: int, start: date, count: int) -> None:
    for i in range(count):
        day = start.fromordinal(start.toordinal() + i)
        create_entry(
            conn, amount=2000, unit=Unit.CALORIES, occurred_on=day, allowance_ids=[allowance_id],
            today=day, source=Source.SCRIPT,
        )


def _finish_sessions_across_weeks(conn: sqlite3.Connection, program_id: int, dates: list[date]) -> None:
    for occurred_on in dates[:-1]:
        _run_session(conn, program_id, occurred_on, sets=[5, 5, 5])
    _run_session(conn, program_id, dates[-1], sets=[10, 10, 10], rir=3)


_BLOCK_START = date(2026, 1, 5)
_DUE_TODAY = date(2026, 2, 16)  # _BLOCK_START + 42 days


def _gate_passing_program(conn: sqlite3.Connection) -> tuple[int, int]:
    """`(program_id, slot_id)` with every data-gate series satisfied and
    the Block pre-opened at `_BLOCK_START` so `_DUE_TODAY` is cadence-due
    -- matches `tests/test_block_review.py`'s own fixture exactly, driven
    through HTTP from here."""
    program_id, slot_id = _program_with_slot(conn)
    from core.training.block import current_block_for

    current_block_for(conn, program_id, _BLOCK_START)

    weight_goal_id = _weight_goal(conn)
    _add_weight_readings(conn, weight_goal_id, date(2026, 1, 1), 29)

    calorie_allowance_id = _calorie_allowance(conn)
    _log_calorie_days(conn, calorie_allowance_id, date(2026, 1, 1), 21)

    session_dates = [
        date(2026, 1, 5), date(2026, 1, 6),
        date(2026, 1, 12), date(2026, 1, 13),
        date(2026, 1, 19), date(2026, 1, 20),
        date(2026, 1, 26), date(2026, 1, 27),
    ]
    _finish_sessions_across_weeks(conn, program_id, session_dates)
    return program_id, slot_id


# ---------------------------------------------------------------------------
# 404s
# ---------------------------------------------------------------------------


class Test404ForUnknownProgram:
    def test_get_404s(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=_DUE_TODAY)
        response = client.get("/programs/999999/block-review")
        assert response.status_code == 404

    def test_generate_404s(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=_DUE_TODAY)
        _use_model(_CountingModel())
        response = client.post("/programs/999999/block-review/generate")
        assert response.status_code == 404

    def test_apply_404s(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=_DUE_TODAY)
        response = client.post(
            "/programs/999999/block-review/apply",
            json={"confirmed": True, "selected_slot_ids": []},
        )
        assert response.status_code == 404


# ---------------------------------------------------------------------------
# GET never generates
# ---------------------------------------------------------------------------


class TestGetNeverGenerates:
    def test_get_calls_no_model_and_writes_no_note(self, conn: sqlite3.Connection, client_factory):
        """Mutant: have the GET route call `generate_block_review` (or
        otherwise reach `get_model_caller`) -- `model.calls` would then
        be non-empty and this test fails."""
        program_id, _slot_id = _gate_passing_program(conn)
        client = client_factory(today=_DUE_TODAY)
        model = _CountingModel()
        _use_model(model)

        response = client.get(f"/programs/{program_id}/block-review")
        assert response.status_code == 200
        assert len(model.calls) == 0

        rows = conn.execute("SELECT COUNT(*) AS n FROM coaching_note").fetchone()
        assert rows["n"] == 0

    def test_get_surfaces_due_and_gate(self, conn: sqlite3.Connection, client_factory):
        program_id, _slot_id = _gate_passing_program(conn)
        client = client_factory(today=_DUE_TODAY)
        body = client.get(f"/programs/{program_id}/block-review").json()
        assert body["due"] is True
        assert body["gate"] == {"ok": True, "shortfalls": [], "message": None}
        assert body["note"] is None

    def test_get_names_shortfalls_on_an_empty_program(self, conn: sqlite3.Connection, client_factory):
        program_id, _slot_id = _program_with_slot(conn)
        _weight_goal(conn)
        client = client_factory(today=date(2026, 6, 1))
        body = client.get(f"/programs/{program_id}/block-review").json()
        assert body["gate"]["ok"] is False
        assert body["gate"]["shortfalls"] == [
            "0 of 21 weigh-ins",
            "0 of 21 days with calories logged",
            "0 of 8 sessions",
        ]
        assert body["gate"]["message"].startswith("not enough data yet: ")

    def test_get_400s_with_no_weight_goal_configured(self, conn: sqlite3.Connection, client_factory):
        program_id, _slot_id = _program_with_slot(conn)
        client = client_factory(today=date(2026, 6, 1))
        response = client.get(f"/programs/{program_id}/block-review")
        assert response.status_code == 400


# ---------------------------------------------------------------------------
# generate: idempotent per Block, never a partial write
# ---------------------------------------------------------------------------


class TestGenerateIdempotentPerBlock:
    def test_second_call_returns_the_existing_note_without_a_second_model_call(
        self, conn: sqlite3.Connection, client_factory
    ):
        """Mutant: drop the `_already_reviewed_block` replay (just
        `return _serialize_result(result)` unconditionally) -- the
        second call's `note` would come back `None`/status `not_due`
        instead of the first call's stored note, failing the equality
        assertion below even though `model.calls` would still (correctly)
        stay at 1."""
        program_id, slot_id = _gate_passing_program(conn)
        client = client_factory(today=_DUE_TODAY)
        model = _CountingModel()
        _use_model(model)

        first = client.post(f"/programs/{program_id}/block-review/generate").json()
        assert first["status"] == "generated"
        assert first["note"] == "Solid block overall."
        assert len(model.calls) == 1

        second = client.post(f"/programs/{program_id}/block-review/generate").json()
        assert second["status"] == "generated"
        assert second["note"] == first["note"]
        assert second["block_id"] == first["block_id"]
        assert len(model.calls) == 1  # unchanged -- no second model call

        slot = get_slot_or_raise(conn, slot_id)
        assert slot["load"] == 1000  # generate alone never writes a Slot

    def test_refused_when_the_gate_is_unmet_and_calls_no_model(
        self, conn: sqlite3.Connection, client_factory
    ):
        program_id, _slot_id = _program_with_slot(conn)
        _weight_goal(conn)
        from core.training.block import current_block_for

        # Pre-open the Block at `_BLOCK_START` so it is cadence-DUE by
        # `_DUE_TODAY` (42 elapsed days) -- with no weight/calorie/
        # session data logged at all, so the gate is unmet.
        current_block_for(conn, program_id, _BLOCK_START)
        client = client_factory(today=_DUE_TODAY)
        model = _CountingModel()
        _use_model(model)

        response = client.post(f"/programs/{program_id}/block-review/generate")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "refused"
        assert body["shortfalls"] == [
            "0 of 21 weigh-ins",
            "0 of 21 days with calories logged",
            "0 of 8 sessions",
        ]
        assert len(model.calls) == 0

    def test_not_due_calls_no_model(self, conn: sqlite3.Connection, client_factory):
        program_id, _slot_id = _program_with_slot(conn)
        _weight_goal(conn)
        client = client_factory(today=date(2020, 1, 2))  # Program created 2020-01-01
        model = _CountingModel()
        _use_model(model)

        body = client.post(f"/programs/{program_id}/block-review/generate").json()
        assert body["status"] == "not_due"
        assert len(model.calls) == 0


# ---------------------------------------------------------------------------
# apply: confirmation-gated, opt-in per Slot, never partial
# ---------------------------------------------------------------------------


class TestApplyConfirmationGate:
    def test_refuses_without_confirmed(self, conn: sqlite3.Connection, client_factory):
        """Mutant: drop the `if not body.confirmed: raise` guard --
        this test's 400 assertion fails with a 200 instead."""
        program_id, slot_id = _gate_passing_program(conn)
        client = client_factory(today=_DUE_TODAY)
        model = _CountingModel()
        _use_model(model)
        client.post(f"/programs/{program_id}/block-review/generate")

        response = client.post(
            f"/programs/{program_id}/block-review/apply",
            json={"confirmed": False, "selected_slot_ids": [slot_id]},
        )
        assert response.status_code == 400
        assert get_slot_or_raise(conn, slot_id)["load"] == 1000

    def test_applies_only_the_selected_slots_and_nothing_else(
        self, conn: sqlite3.Connection, client_factory
    ):
        """Mutant: `apply_block_review_route` ignoring `selected_slot_ids`
        and applying the full diff regardless -- an empty selection
        would then still bump the Slot's load to 1100, failing this
        test's `== 1000` assertion."""
        program_id, slot_id = _gate_passing_program(conn)
        client = client_factory(today=_DUE_TODAY)
        model = _CountingModel()
        _use_model(model)
        generated = client.post(f"/programs/{program_id}/block-review/generate").json()
        assert generated["diff"][0]["slot_id"] == slot_id
        assert generated["diff"][0]["next"]["load"] == 1100

        # Reject everything -- confirmed, but nothing selected.
        rejected = client.post(
            f"/programs/{program_id}/block-review/apply",
            json={"confirmed": True, "selected_slot_ids": []},
        ).json()
        assert rejected == {"ok": True, "written": 0}
        assert get_slot_or_raise(conn, slot_id)["load"] == 1000

        # Now accept it.
        applied = client.post(
            f"/programs/{program_id}/block-review/apply",
            json={"confirmed": True, "selected_slot_ids": [slot_id]},
        ).json()
        assert applied == {"ok": True, "written": 1}
        slot = get_slot_or_raise(conn, slot_id)
        assert slot["load"] == 1100
        assert slot["rep_lo"] == 8

    def test_unknown_slot_id_in_selection_is_refused(
        self, conn: sqlite3.Connection, client_factory
    ):
        program_id, _slot_id = _gate_passing_program(conn)
        client = client_factory(today=_DUE_TODAY)
        model = _CountingModel()
        _use_model(model)
        client.post(f"/programs/{program_id}/block-review/generate")

        response = client.post(
            f"/programs/{program_id}/block-review/apply",
            json={"confirmed": True, "selected_slot_ids": [999999]},
        )
        assert response.status_code == 400

    def test_generate_never_writes_a_slot_itself(self, conn: sqlite3.Connection, client_factory):
        """Mutant: call `apply_program_diff` from inside the generate
        route -- the Slot's load would already read 1100 right after
        `generate`, before `apply` is ever called, failing this test."""
        program_id, slot_id = _gate_passing_program(conn)
        client = client_factory(today=_DUE_TODAY)
        model = _CountingModel()
        _use_model(model)
        client.post(f"/programs/{program_id}/block-review/generate")
        assert get_slot_or_raise(conn, slot_id)["load"] == 1000
