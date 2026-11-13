"""Ticket 150: `POST /sessions/{id}/swap` -- one route for the swap, refusals
with a reason (409 for the log or Card in the way, 400 for a bad request),
never a false `{"ok": true}`."""
from __future__ import annotations

from datetime import date

import pytest

from core.sources import Source
from core.training.programs import create_card, create_program
from core.training.session_log import log_set, session_detail
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot

_DAY = date(2026, 3, 2)


@pytest.fixture
def env(conn, client_factory):
    area_id = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]

    def exercise(slug: str) -> int:
        return conn.execute(
            "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
            "VALUES (?, ?, 'dumbbell', 'beginner', '[]', '[]')",
            (slug, slug.title()),
        ).lastrowid

    press, incline, curl = exercise("press"), exercise("incline"), exercise("curl")
    conn.commit()
    program_id = create_program(conn, area_id, "Full Body", today=_DAY)
    card_id = create_card(conn, program_id, "B")
    slot_id = create_slot(conn, card_id, press, 2, 8, 10, 1350, increment=50)
    create_slot(conn, card_id, curl, 2, 12, 15, 250)
    session_id = open_session(conn, program_id, _DAY, source=Source.SCRIPT)
    ps_id = session_detail(conn, session_id)["exercises"][0]["prescribed_set"]["id"]
    return {
        "conn": conn, "client": client_factory(today=_DAY), "session_id": session_id,
        "ps_id": ps_id, "slot_id": slot_id, "press": press, "incline": incline, "curl": curl,
    }


def _post(env, body, session_id=None):
    return env["client"].post(f"/sessions/{session_id or env['session_id']}/swap", json=body)


def _slot_exercise(env) -> int:
    return env["conn"].execute("SELECT exercise_id FROM slot WHERE id = ?", (env["slot_id"],)).fetchone()[0]


def test_a_swap_answers_what_it_wrote(env):
    finish_session(env["conn"], env["session_id"], today=_DAY)
    response = _post(env, {"prescribed_set_id": env["ps_id"], "exercise_id": env["incline"]})
    assert response.status_code == 200
    assert response.json() == {
        "slot_id": env["slot_id"], "prescribed_set_id": env["ps_id"], "exercise_id": env["incline"],
    }
    assert _slot_exercise(env) == env["incline"]


@pytest.mark.parametrize(
    ("body", "status", "detail"),
    [
        ({"exercise_id": "press"}, 400, "already Press"),
        ({"exercise_id": "curl"}, 409, "already has Curl"),
        ({"exercise_id": True}, 400, "exercise_id must be an int"),
        ({"exercise_id": 99999}, 400, "does not exist"),
        ({"prescribed_set_id": True}, 400, "prescribed_set_id must be an int"),
    ],
)
def test_refusals_carry_a_reason_and_write_nothing(env, body, status, detail):
    resolved = {"prescribed_set_id": env["ps_id"], "exercise_id": env["incline"]}
    resolved |= {k: env.get(v, v) if isinstance(v, str) else v for k, v in body.items()}
    response = _post(env, resolved)
    assert response.status_code == status
    assert detail in response.json()["detail"]
    assert _slot_exercise(env) == env["press"]


def test_a_lifted_set_is_a_409(env):
    log_set(env["conn"], env["session_id"], env["ps_id"], 9, 1350, source=Source.SCRIPT)
    response = _post(env, {"prescribed_set_id": env["ps_id"], "exercise_id": env["incline"]})
    assert response.status_code == 409
    assert "logged set" in response.json()["detail"]
    assert _slot_exercise(env) == env["press"]


def test_a_retired_exercise_is_a_400(env):
    env["conn"].execute("UPDATE exercise SET deleted_at = '2026-01-01' WHERE id = ?", (env["incline"],))
    env["conn"].commit()
    response = _post(env, {"prescribed_set_id": env["ps_id"], "exercise_id": env["incline"]})
    assert response.status_code == 400
    assert "retired" in response.json()["detail"]


def test_an_unknown_key_is_refused(env):
    response = _post(
        env, {"prescribed_set_id": env["ps_id"], "exercise_id": env["incline"], "load": 500}
    )
    assert response.status_code == 422
    assert _slot_exercise(env) == env["press"]


def test_an_unknown_session_is_a_404(env):
    response = _post(env, {"prescribed_set_id": env["ps_id"], "exercise_id": env["incline"]}, 9999)
    assert response.status_code == 404
