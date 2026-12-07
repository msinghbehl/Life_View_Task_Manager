"""The training MSW fixtures have the shape the real routes return (ticket 142 D4).

The mocked Playwright suite cannot catch a client that misreads the server
when the mock copies the client's belief: ticket 137's `muscles` was typed as
an array by the client and served as an array by four fixtures, while the
route returned `{"primary": [...], "secondary": [...]}`. The base payloads now
live in `web/tests/e2e/fixtures/training/*.json`, the TS fixtures spread them,
and this file seeds a database through `core`, calls the real routes, and
fails on any structural difference between a response and its fixture.

A *shape* is the keys and the JSON type of every value, recursively, with an
array reduced to the shape of its first element. A value that is `null` on one
side and a string on the other differs, so a base fixture picks a deliberate
non-null sample and the seed below produces the same.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path

import pytest

from core.sources import Source
from core.training.bouts import log_bout, log_standalone_bout
from core.training.cardio_slots import create_cardio_slot
from core.training.programs import create_card, create_program
from core.training.session_log import log_set
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot

FIXTURES = Path(__file__).resolve().parent.parent / "web" / "tests" / "e2e" / "fixtures" / "training"
TODAY = date(2026, 11, 9)


def shape_of(value: object) -> object:
    if isinstance(value, dict):
        return {key: shape_of(item) for key, item in value.items()}
    if isinstance(value, list):
        return [shape_of(value[0])] if value else []
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    return "string" if isinstance(value, str) else type(value).__name__


def shape_diffs(real: object, fixture: object, path: str = "") -> list[str]:
    """Every place `fixture` disagrees with `real`, each named by its path."""
    where = path or "<root>"
    if isinstance(real, dict) and isinstance(fixture, dict):
        diffs = [f"{path}.{k}: missing from the fixture" if path else f"{k}: missing from the fixture"
                 for k in real.keys() - fixture.keys()]
        diffs += [f"{path}.{k}: not in the real response" if path else f"{k}: not in the real response"
                  for k in fixture.keys() - real.keys()]
        for key in real.keys() & fixture.keys():
            diffs += shape_diffs(real[key], fixture[key], f"{path}.{key}" if path else key)
        return diffs
    if isinstance(real, list) and isinstance(fixture, list):
        if not real or not fixture:
            return [f"{where}: one side is an empty array, so its element shape is unchecked"] if (
                bool(real) != bool(fixture)
            ) else []
        return shape_diffs(real[0], fixture[0], f"{path}[]")
    real_kind = real if isinstance(real, str) else type(real).__name__
    fixture_kind = fixture if isinstance(fixture, str) else type(fixture).__name__
    if isinstance(real, (dict, list)) or isinstance(fixture, (dict, list)) or real_kind != fixture_kind:
        return [f"{where}: {_kind(real)} vs {_kind(fixture)}"]
    return []


def _kind(shape: object) -> str:
    return "object" if isinstance(shape, dict) else "array" if isinstance(shape, list) else str(shape)


def fixture_json(name: str) -> object:
    return json.loads((FIXTURES / name).read_text())


@pytest.fixture
def seeded(conn: sqlite3.Connection, client_factory):
    """A barbell Bench Press with cues, images, a demo link and both muscle
    roles, on a Card of a Program, then a Stationary Bike cardio Slot with
    notes (ticket 176) so every cardio key carries a non-null sample."""
    area_id = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    exercise_id = conn.execute(
        "INSERT INTO exercise (slug, name, force, mechanic, equipment, level, cues_json, images_json, demo_url) "
        "VALUES ('bench-press', 'Bench Press', 'push', 'compound', 'barbell', 'intermediate', ?, ?, ?)",
        (
            json.dumps(["Brace your core.", "Keep a neutral spine."]),
            json.dumps(["Bench_Press/0.jpg", "Bench_Press/1.jpg"]),
            "https://example.com/bench-demo",
        ),
    ).lastrowid
    conn.executemany(
        "INSERT INTO exercise_muscle (exercise_id, muscle, role) VALUES (?, ?, ?)",
        [(exercise_id, "chest", "primary"), (exercise_id, "triceps", "secondary")],
    )
    conn.commit()
    program_id = create_program(conn, area_id, "Push day", today=TODAY)
    card_id = create_card(conn, program_id, "Push day")
    create_slot(conn, card_id, exercise_id, 3, 8, 10, 1350)
    bike_id = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json, kind) "
        "VALUES ('stationary-bike', 'Stationary Bike', 'machine', 'beginner', '[]', '[]', 'cardio')"
    ).lastrowid
    conn.commit()
    create_cardio_slot(conn, card_id, bike_id, 25, 35, 2, increment=5, notes="Easy spin")
    return {"client": client_factory(today=TODAY), "exercise_id": exercise_id, "program_id": program_id, "conn": conn}


def _open_with_a_logged_set(seeded: dict) -> int:
    conn = seeded["conn"]
    session_id = open_session(conn, seeded["program_id"], TODAY, source=Source.WEB)
    prescribed = conn.execute("SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)).fetchone()["id"]
    log_set(conn, session_id, prescribed, 8, 1350, source=Source.WEB, rir=1)
    bout = conn.execute("SELECT id FROM prescribed_bout WHERE session_id = ?", (session_id,)).fetchone()["id"]
    log_bout(conn, session_id, bout, 1925, 2, 5400, 141, source=Source.WEB)
    return session_id


class TestShapeOf:
    def test_an_array_reduces_to_its_first_element(self):
        assert shape_of({"a": [{"b": 1}, {"b": 2}]}) == {"a": [{"b": "number"}]}

    def test_booleans_are_not_numbers(self):
        assert shape_of(True) == "boolean"

    def test_muscles_as_an_array_differs_from_muscles_as_an_object(self):
        real = shape_of({"muscles": {"primary": ["chest"], "secondary": []}})
        stale = shape_of({"muscles": [{"muscle": "chest", "role": "primary"}]})
        assert shape_diffs(real, stale) == ["muscles: object vs array"]


class TestFixturesHaveTheServersShape:
    def test_exercise_detail(self, seeded):
        real = seeded["client"].get(f"/exercises/{seeded['exercise_id']}").json()
        assert shape_diffs(shape_of(real), shape_of(fixture_json("exercise-detail.json"))) == []

    def test_open_session_detail(self, seeded):
        session_id = _open_with_a_logged_set(seeded)
        real = seeded["client"].get(f"/sessions/{session_id}").json()
        assert shape_diffs(shape_of(real), shape_of(fixture_json("session-detail.json"))) == []

    def test_today_returns_that_session_detail_when_open(self, seeded):
        _open_with_a_logged_set(seeded)
        real = seeded["client"].get(f"/sessions/today?program_id={seeded['program_id']}").json()
        fixture = {"status": "open", "session": fixture_json("session-detail.json")}
        assert shape_diffs(shape_of(real), shape_of(fixture)) == []

    def test_today_preview(self, seeded):
        real = seeded["client"].get(f"/sessions/today?program_id={seeded['program_id']}").json()
        assert shape_diffs(shape_of(real), shape_of(fixture_json("today-preview.json"))) == []

    def test_progression(self, seeded):
        session_id = _open_with_a_logged_set(seeded)
        real = seeded["client"].get(f"/sessions/{session_id}/progression").json()
        assert shape_diffs(shape_of(real), shape_of(fixture_json("progression.json"))) == []

    def test_a_finished_session_has_the_same_detail_shape(self, seeded):
        session_id = _open_with_a_logged_set(seeded)
        finish_session(seeded["conn"], session_id, today=TODAY)
        real = seeded["client"].get(f"/sessions/{session_id}").json()
        fixture = fixture_json("session-detail.json")
        fixture["session"]["finished_at"] = "2026-11-09T19:00:00.000Z"
        assert shape_diffs(shape_of(real), shape_of(fixture)) == []

    def test_program_next(self, seeded):
        """Ticket 153: the Card editor's read, every live Slot as it next opens."""
        real = seeded["client"].get(f"/programs/{seeded['program_id']}/next").json()
        assert shape_diffs(shape_of(real), shape_of(fixture_json("program-next.json"))) == []

    def test_exercise_search(self, seeded):
        real = seeded["client"].get("/exercises?q=bench&limit=50").json()
        assert shape_diffs(shape_of(real), shape_of(fixture_json("exercise-list.json"))) == []

    @pytest.mark.parametrize("for_good", [True, False])
    def test_swap(self, seeded, for_good):
        """Tickets 150/152: `POST /sessions/{id}/swap` on an open Session's set.
        Just this Session answers `slot_id: null`: no Slot changed."""
        conn = seeded["conn"]
        other = conn.execute(
            "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
            "VALUES ('incline-press', 'Incline Press', 'dumbbell', 'beginner', '[]', '[]')"
        ).lastrowid
        conn.commit()
        session_id = open_session(conn, seeded["program_id"], TODAY, source=Source.WEB)
        prescribed = conn.execute(
            "SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)
        ).fetchone()["id"]
        response = seeded["client"].post(
            f"/sessions/{session_id}/swap",
            json={"prescribed_set_id": prescribed, "exercise_id": other, "for_good": for_good},
        )
        assert response.status_code == 200
        fixture = fixture_json("swap.json") | ({} if for_good else {"slot_id": None})
        assert shape_diffs(shape_of(response.json()), shape_of(fixture)) == []

    def test_recent_standalone_bouts(self, seeded):
        """Ticket 176 D5: `GET /bouts?since=`, the Train page's Recent cardio."""
        conn = seeded["conn"]
        bike = conn.execute("SELECT id FROM exercise WHERE slug = 'stationary-bike'").fetchone()["id"]
        log_standalone_bout(conn, bike, TODAY, 1800, 2, 5000, 138, source=Source.WEB, today=TODAY)
        real = seeded["client"].get("/bouts?since=2026-10-27").json()
        assert shape_diffs(shape_of(real), shape_of(fixture_json("recent-bouts.json"))) == []
