"""Ticket 152: `POST /sessions/{id}/swap` takes a required `for_good` bool,
and swaps a block with logged sets. A missing or non-bool scope is a 400:
never default a scope the user did not pick."""
from __future__ import annotations

from datetime import date

import pytest

from core.sources import Source
from core.training.programs import create_card, create_program
from core.training.session_log import log_set, session_detail
from core.training.sessions import open_session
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
    log_set(conn, session_id, ps_id, 9, 1350, source=Source.SCRIPT)
    return {
        "conn": conn, "client": client_factory(today=_DAY), "session_id": session_id,
        "ps_id": ps_id, "slot_id": slot_id, "press": press, "incline": incline, "curl": curl,
    }


def _post(env, **body):
    full = {"prescribed_set_id": env["ps_id"], "exercise_id": env["incline"], **body}
    return env["client"].post(f"/sessions/{env['session_id']}/swap", json=full)


def _exercises(env) -> tuple[int, int]:
    conn = env["conn"]
    slot = conn.execute("SELECT exercise_id FROM slot WHERE id = ?", (env["slot_id"],)).fetchone()[0]
    ps = conn.execute("SELECT exercise_id FROM prescribed_set WHERE id = ?", (env["ps_id"],)).fetchone()[0]
    return slot, ps


def test_a_lifted_block_swaps_for_good(env):
    response = _post(env, for_good=True)
    assert response.status_code == 200
    assert response.json() == {
        "slot_id": env["slot_id"], "prescribed_set_id": env["ps_id"], "exercise_id": env["incline"],
    }
    assert _exercises(env) == (env["incline"], env["incline"])


def test_a_lifted_block_swaps_just_this_session(env):
    response = _post(env, for_good=False)
    assert response.status_code == 200
    assert response.json() == {
        "slot_id": None, "prescribed_set_id": env["ps_id"], "exercise_id": env["incline"],
    }
    assert _exercises(env) == (env["press"], env["incline"])


def test_a_missing_for_good_is_a_400(env):
    response = env["client"].post(
        f"/sessions/{env['session_id']}/swap",
        json={"prescribed_set_id": env["ps_id"], "exercise_id": env["incline"]},
    )
    assert response.status_code == 400
    assert "for_good must be true or false" in response.json()["detail"]
    assert _exercises(env) == (env["press"], env["press"])


@pytest.mark.parametrize("bad", [1, "true", None])
def test_a_non_bool_for_good_is_a_400(env, bad):
    response = _post(env, for_good=bad)
    assert response.status_code == 400
    assert "for_good must be true or false" in response.json()["detail"]
    assert _exercises(env) == (env["press"], env["press"])


@pytest.mark.parametrize(("for_good", "detail"), [(True, "Card already has Curl"), (False, "session already has Curl")])
def test_an_exercise_already_there_is_a_409(env, for_good, detail):
    response = _post(env, exercise_id=env["curl"], for_good=for_good)
    assert response.status_code == 409
    assert detail in response.json()["detail"]
    assert _exercises(env) == (env["press"], env["press"])
