"""`GET/POST/DELETE /sessions`, `GET /sessions/today` (ticket 107c) -- the
Session lifecycle's HTTP layer over `core.training.sessions`/`core.training.ring`, reviewed
here for the first time. Covers the open/preview/idempotency/ring
behaviour a route can get wrong even when `core` is correct underneath;
per-set logging, RIR and finish live in `tests/test_api_training_session_log.py`
to stay under this project's ~300-line file convention."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _make_exercise(conn: sqlite3.Connection, slug: str = "bench_press") -> int:
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json) "
        "VALUES (?, ?, 'beginner', '[]', '[]')",
        (slug, slug.replace("_", " ").title()),
    )
    conn.commit()
    return cursor.lastrowid


def _program_with_one_slot(conn: sqlite3.Connection, client) -> tuple[int, int, int]:
    """`(program_id, card_id, slot_id)` -- single-card, single-slot
    Program: 3x8-12 @ 135."""
    program_id = client.post(
        "/programs", json={"area_id": _area_id(conn), "name": "PPL"}
    ).json()["id"]
    card_id = client.post(f"/programs/{program_id}/cards", json={"name": "Push"}).json()["id"]
    exercise_id = _make_exercise(conn)
    slot_id = client.post(
        f"/cards/{card_id}/slots",
        json={"exercise_id": exercise_id, "target_sets": 3, "rep_lo": 8, "rep_hi": 12, "load": 135},
    ).json()["id"]
    return program_id, card_id, slot_id


def _prescribed_set_count(conn: sqlite3.Connection, session_id: int) -> int:
    return conn.execute(
        "SELECT COUNT(*) AS n FROM prescribed_set WHERE session_id = ?", (session_id,)
    ).fetchone()["n"]


def _session_count(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) AS n FROM session").fetchone()["n"]


class TestTodayPreview:
    def test_get_today_with_no_open_session_previews_without_creating_one(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        program_id, card_id, slot_id = _program_with_one_slot(conn, client)

        before = _session_count(conn)
        response = client.get("/sessions/today", params={"program_id": program_id})
        after = _session_count(conn)

        assert response.status_code == 200
        assert response.json()["status"] == "preview"
        assert response.json()["card"]["id"] == card_id
        assert after == before  # ⚠️ a preview must never write a row

    def test_get_today_with_an_open_session_returns_it_instead_of_previewing(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        program_id, _, _ = _program_with_one_slot(conn, client)
        session_id = client.post("/sessions", json={"program_id": program_id}).json()["id"]

        response = client.get("/sessions/today", params={"program_id": program_id})
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "open"
        assert body["session"]["session"]["id"] == session_id

    def test_get_today_404s_for_unknown_program(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        response = client.get("/sessions/today", params={"program_id": 999999})
        assert response.status_code == 404

    def test_get_today_400s_for_a_program_with_no_cards(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        program_id = client.post(
            "/programs", json={"area_id": _area_id(conn), "name": "Empty"}
        ).json()["id"]
        response = client.get("/sessions/today", params={"program_id": program_id})
        assert response.status_code == 400


class TestOpenSession:
    def test_open_session_freezes_the_cards_live_slots(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        program_id, card_id, _ = _program_with_one_slot(conn, client)
        session_id = client.post("/sessions", json={"program_id": program_id}).json()["id"]

        row = conn.execute("SELECT * FROM session WHERE id = ?", (session_id,)).fetchone()
        assert row["card_id"] == card_id
        assert row["occurred_on"] == "2026-01-01"
        assert row["finished_at"] is None
        assert _prescribed_set_count(conn, session_id) == 1

    def test_open_session_writes_source_web_on_the_stored_row(
        self, conn: sqlite3.Connection, client_factory
    ):
        """CLAUDE.md/ticket 107c: assert the STORED value, never a value
        the test itself hands in -- a hardcoded `source` in the test would
        prove nothing about what the route actually wrote (the exact trap
        that bit phase 107b)."""
        client = client_factory(today=date(2026, 1, 1))
        program_id, _, _ = _program_with_one_slot(conn, client)
        session_id = client.post("/sessions", json={"program_id": program_id}).json()["id"]
        row = conn.execute("SELECT source FROM session WHERE id = ?", (session_id,)).fetchone()
        assert row["source"] == Source.WEB.value

    def test_open_session_uses_the_injected_today_not_the_wall_clock(
        self, conn: sqlite3.Connection, client_factory
    ):
        fixed_today = date(2020, 3, 4)
        client = client_factory(today=fixed_today)
        program_id, _, _ = _program_with_one_slot(conn, client)
        session_id = client.post("/sessions", json={"program_id": program_id}).json()["id"]
        row = conn.execute(
            "SELECT occurred_on FROM session WHERE id = ?", (session_id,)
        ).fetchone()
        assert row["occurred_on"] == fixed_today.isoformat()

    def test_open_session_twice_returns_the_same_id_and_does_not_duplicate_prescribed_sets(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        program_id, _, _ = _program_with_one_slot(conn, client)
        first_id = client.post("/sessions", json={"program_id": program_id}).json()["id"]
        second_id = client.post("/sessions", json={"program_id": program_id}).json()["id"]

        assert first_id == second_id
        assert _session_count(conn) == 1
        assert _prescribed_set_count(conn, first_id) == 1

    def test_open_session_404s_for_unknown_program(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        response = client.post("/sessions", json={"program_id": 999999})
        assert response.status_code == 404

    def test_open_session_against_a_zero_slot_card_is_refused(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        program_id = client.post(
            "/programs", json={"area_id": _area_id(conn), "name": "Empty"}
        ).json()["id"]
        client.post(f"/programs/{program_id}/cards", json={"name": "Push"})  # no Slots
        before = _session_count(conn)
        response = client.post("/sessions", json={"program_id": program_id})
        assert response.status_code == 400
        assert _session_count(conn) == before  # a refusal never leaves a half-open Session


class TestSessionReadsAndVoid:
    def test_get_session_returns_the_frozen_detail(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        program_id, _, _ = _program_with_one_slot(conn, client)
        session_id = client.post("/sessions", json={"program_id": program_id}).json()["id"]
        response = client.get(f"/sessions/{session_id}")
        assert response.status_code == 200
        body = response.json()
        assert body["session"]["id"] == session_id
        assert body["prescribed_sets"] == 3
        assert body["logged_sets"] == 0
        assert len(body["exercises"]) == 1

    def test_get_session_404s_for_unknown_id(self, conn: sqlite3.Connection, client_factory):
        client = client_factory()
        response = client.get("/sessions/999999")
        assert response.status_code == 404

    def test_list_sessions_filters_by_program(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        program_a, _, _ = _program_with_one_slot(conn, client)
        program_b_id = client.post(
            "/programs", json={"area_id": _area_id(conn), "name": "Other"}
        ).json()["id"]
        client.post(f"/programs/{program_b_id}/cards", json={"name": "Legs"})
        client.post("/sessions", json={"program_id": program_a})

        response = client.get("/sessions", params={"program_id": program_a})
        assert response.status_code == 200
        body = response.json()
        assert len(body) == 1
        assert body[0]["program_id"] == program_a

    def test_list_sessions_rejects_an_invalid_date(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory()
        response = client.get("/sessions", params={"from": "not-a-date"})
        assert response.status_code == 400

    def test_void_session_is_soft(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        program_id, _, _ = _program_with_one_slot(conn, client)
        session_id = client.post("/sessions", json={"program_id": program_id}).json()["id"]
        response = client.delete(f"/sessions/{session_id}")
        assert response.status_code == 204
        assert conn.execute(
            "SELECT deleted_at FROM session WHERE id = ?", (session_id,)
        ).fetchone()["deleted_at"] is not None

    def test_void_session_404s_for_unknown_id(self, conn: sqlite3.Connection, client_factory):
        client = client_factory()
        response = client.delete("/sessions/999999")
        assert response.status_code == 404

    def test_void_session_route_passes_the_requests_own_today_to_the_repair_hook(
        self, conn: sqlite3.Connection, client_factory, monkeypatch: pytest.MonkeyPatch
    ):
        """M3, extended to the new `void_session_route` (H2a): a wrong
        `today` here would feed `apply_correction_xp_high_water`'s
        OVERWRITE with the wrong re-fold date, not just a cosmetic log
        line -- see the sibling tests in
        `tests/test_api_training_session_log.py` for `void_set_route`/
        `finish_session_route`."""
        import core.training.sessions as sessions_module

        captured: dict[str, date] = {}

        def _fake_on_correction(conn: sqlite3.Connection, today: date, repaired_on: date) -> None:
            captured["today"] = today

        monkeypatch.setattr(sessions_module, "on_correction", _fake_on_correction)

        client = client_factory(today=date(2026, 3, 15))
        program_id, _, _ = _program_with_one_slot(conn, client)
        session_id = client.post("/sessions", json={"program_id": program_id}).json()["id"]
        response = client.delete(f"/sessions/{session_id}")
        assert response.status_code == 204
        assert captured["today"] == date(2026, 3, 15)

    def test_voiding_a_finished_session_rewinds_the_ring(
        self, conn: sqlite3.Connection, client_factory
    ):
        """LVTM-0032: the ring is a fold over finished, live Sessions --
        finishing A then B advances to Card B's successor; voiding B's
        Session must rewind the ring back to B, proven here through the
        HTTP surface end to end."""
        client = client_factory(today=date(2026, 1, 1))
        program_id = client.post(
            "/programs", json={"area_id": _area_id(conn), "name": "PPL"}
        ).json()["id"]
        card_a = client.post(f"/programs/{program_id}/cards", json={"name": "A"}).json()["id"]
        card_b = client.post(f"/programs/{program_id}/cards", json={"name": "B"}).json()["id"]
        exercise_id = _make_exercise(conn)
        for card_id in (card_a, card_b):
            client.post(
                f"/cards/{card_id}/slots",
                json={"exercise_id": exercise_id, "target_sets": 1, "rep_lo": 5, "rep_hi": 5, "load": 45},
            )

        session_a = client.post("/sessions", json={"program_id": program_id}).json()["id"]
        client.post(f"/sessions/{session_a}/finish")

        preview = client.get("/sessions/today", params={"program_id": program_id}).json()
        assert preview["card"]["id"] == card_b  # ring advanced past A

        client.delete(f"/sessions/{session_a}")
        preview_after_void = client.get(
            "/sessions/today", params={"program_id": program_id}
        ).json()
        assert preview_after_void["card"]["id"] == card_a  # ring rewound
