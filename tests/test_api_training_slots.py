"""`POST/PATCH/DELETE /slots`, `/cards/{id}/slots` (ticket 107c) -- a thin
HTTP layer over `core.training.slots`, reviewed here for the first time. Focuses on
what only the HTTP layer can get wrong: the `Any`-typed prescription
fields must reach `core.training.slots`'s guards unmolested (never coerced with
`int(...)`/`float(...)` first, which would launder a bad value), the
whitelist refusing a foreign field, and 404 vs 400."""
from __future__ import annotations

import sqlite3
from datetime import date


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


def _program_and_card(conn: sqlite3.Connection, client) -> tuple[int, int]:
    program_id = client.post(
        "/programs", json={"area_id": _area_id(conn), "name": "PPL"}
    ).json()["id"]
    card_id = client.post(f"/programs/{program_id}/cards", json={"name": "Push"}).json()["id"]
    return program_id, card_id


_BASE_PRESCRIPTION = {"target_sets": 3, "rep_lo": 8, "rep_hi": 12, "load": 135}


class TestCreateSlot:
    def test_create_slot_returns_id(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        _, card_id = _program_and_card(conn, client)
        exercise_id = _make_exercise(conn)
        response = client.post(
            f"/cards/{card_id}/slots",
            json={"exercise_id": exercise_id, **_BASE_PRESCRIPTION},
        )
        assert response.status_code == 201
        slot_id = response.json()["id"]
        row = conn.execute("SELECT * FROM slot WHERE id = ?", (slot_id,)).fetchone()
        assert row["target_sets"] == 3
        assert row["rep_lo"] == 8
        assert row["rep_hi"] == 12
        assert row["load"] == 135

    def test_create_slot_404s_for_unknown_card(self, conn: sqlite3.Connection, client_factory):
        client = client_factory()
        exercise_id = _make_exercise(conn)
        response = client.post(
            "/cards/999999/slots", json={"exercise_id": exercise_id, **_BASE_PRESCRIPTION}
        )
        assert response.status_code == 404

    def test_create_slot_400s_for_unknown_exercise(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        _, card_id = _program_and_card(conn, client)
        response = client.post(
            f"/cards/{card_id}/slots", json={"exercise_id": 999999, **_BASE_PRESCRIPTION}
        )
        assert response.status_code == 400

    def test_create_slot_rejects_a_float_load(self, conn: sqlite3.Connection, client_factory):
        """LVTM-0007: a caller that forgot to scale (22.5 instead of 225)
        must be refused, not silently truncated."""
        client = client_factory(today=date(2026, 1, 1))
        _, card_id = _program_and_card(conn, client)
        exercise_id = _make_exercise(conn)
        body = {"exercise_id": exercise_id, **_BASE_PRESCRIPTION, "load": 22.5}
        response = client.post(f"/cards/{card_id}/slots", json=body)
        assert response.status_code == 400

    def test_create_slot_rejects_a_boolean_target_sets(
        self, conn: sqlite3.Connection, client_factory
    ):
        """`isinstance(True, int)` is `True` in Python -- a JSON `true`
        must not silently become the int `1`."""
        client = client_factory(today=date(2026, 1, 1))
        _, card_id = _program_and_card(conn, client)
        exercise_id = _make_exercise(conn)
        body = {"exercise_id": exercise_id, **_BASE_PRESCRIPTION, "target_sets": True}
        response = client.post(f"/cards/{card_id}/slots", json=body)
        assert response.status_code == 400

    def test_create_slot_rejects_bad_rep_range(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        _, card_id = _program_and_card(conn, client)
        exercise_id = _make_exercise(conn)
        body = {"exercise_id": exercise_id, "target_sets": 3, "rep_lo": 10, "rep_hi": 5, "load": 100}
        response = client.post(f"/cards/{card_id}/slots", json=body)
        assert response.status_code == 400

    def test_create_slot_appends_position_by_default(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        _, card_id = _program_and_card(conn, client)
        exercise_id = _make_exercise(conn)
        other_id = _make_exercise(conn, "row")  # one live Slot per exercise (153 D5)
        slot_a = client.post(
            f"/cards/{card_id}/slots", json={"exercise_id": exercise_id, **_BASE_PRESCRIPTION}
        ).json()["id"]
        slot_b = client.post(
            f"/cards/{card_id}/slots", json={"exercise_id": other_id, **_BASE_PRESCRIPTION}
        ).json()["id"]
        rows = conn.execute(
            "SELECT id, position FROM slot WHERE card_id = ? ORDER BY position", (card_id,)
        ).fetchall()
        assert [r["id"] for r in rows] == [slot_a, slot_b]
        assert [r["position"] for r in rows] == [0, 1]


class TestSlotIncrement:
    """`increment` (ticket 108's follow-up, migration `0033`) in the
    create/edit whitelist -- the HTTP layer's own job is the `Any`-typed
    bool/float guard and the clear-vs-omit three-way read; `core.training.slots`'s
    own validation is covered in `tests/test_programs.py`."""

    def test_create_slot_accepts_increment(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        _, card_id = _program_and_card(conn, client)
        exercise_id = _make_exercise(conn)
        response = client.post(
            f"/cards/{card_id}/slots",
            json={"exercise_id": exercise_id, **_BASE_PRESCRIPTION, "increment": 25},
        )
        assert response.status_code == 201
        slot_id = response.json()["id"]
        row = conn.execute("SELECT increment FROM slot WHERE id = ?", (slot_id,)).fetchone()
        assert row["increment"] == 25

    def test_create_slot_rejects_a_boolean_increment(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        _, card_id = _program_and_card(conn, client)
        exercise_id = _make_exercise(conn)
        body = {"exercise_id": exercise_id, **_BASE_PRESCRIPTION, "increment": True}
        response = client.post(f"/cards/{card_id}/slots", json=body)
        assert response.status_code == 400

    def test_create_slot_rejects_a_float_increment(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        _, card_id = _program_and_card(conn, client)
        exercise_id = _make_exercise(conn)
        body = {"exercise_id": exercise_id, **_BASE_PRESCRIPTION, "increment": 2.5}
        response = client.post(f"/cards/{card_id}/slots", json=body)
        assert response.status_code == 400

    def test_edit_slot_sets_increment(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        _, card_id = _program_and_card(conn, client)
        exercise_id = _make_exercise(conn)
        slot_id = client.post(
            f"/cards/{card_id}/slots", json={"exercise_id": exercise_id, **_BASE_PRESCRIPTION}
        ).json()["id"]
        response = client.patch(f"/slots/{slot_id}", json={"increment": 50})
        assert response.status_code == 200
        row = conn.execute("SELECT increment FROM slot WHERE id = ?", (slot_id,)).fetchone()
        assert row["increment"] == 50

    def test_edit_slot_clears_increment_with_explicit_null(
        self, conn: sqlite3.Connection, client_factory
    ):
        """`{"increment": null}` must reach `core.training.slots.edit_slot` as an
        explicit clear, not be mistaken for "not mentioned"."""
        client = client_factory(today=date(2026, 1, 1))
        _, card_id = _program_and_card(conn, client)
        exercise_id = _make_exercise(conn)
        slot_id = client.post(
            f"/cards/{card_id}/slots",
            json={"exercise_id": exercise_id, **_BASE_PRESCRIPTION, "increment": 50},
        ).json()["id"]
        response = client.patch(f"/slots/{slot_id}", json={"increment": None})
        assert response.status_code == 200
        row = conn.execute("SELECT increment FROM slot WHERE id = ?", (slot_id,)).fetchone()
        assert row["increment"] is None

    def test_edit_slot_omitting_increment_leaves_it_untouched(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        _, card_id = _program_and_card(conn, client)
        exercise_id = _make_exercise(conn)
        slot_id = client.post(
            f"/cards/{card_id}/slots",
            json={"exercise_id": exercise_id, **_BASE_PRESCRIPTION, "increment": 50},
        ).json()["id"]
        response = client.patch(f"/slots/{slot_id}", json={"load": 200})
        assert response.status_code == 200
        row = conn.execute("SELECT increment FROM slot WHERE id = ?", (slot_id,)).fetchone()
        assert row["increment"] == 50

    def test_edit_slot_rejects_a_foreign_field_even_alongside_increment(
        self, conn: sqlite3.Connection, client_factory
    ):
        """The whitelist discipline (`extra='forbid'`) must still refuse a
        foreign field even when a legal `increment` rides along in the
        same request -- the exact "mixed with a legal field" shape ticket
        32's postmortem describes, re-run against this new field."""
        client = client_factory(today=date(2026, 1, 1))
        _, card_id = _program_and_card(conn, client)
        exercise_id = _make_exercise(conn)
        slot_id = client.post(
            f"/cards/{card_id}/slots", json={"exercise_id": exercise_id, **_BASE_PRESCRIPTION}
        ).json()["id"]
        response = client.patch(
            f"/slots/{slot_id}", json={"target_date": 1, "increment": 50}
        )
        assert response.status_code == 422
        row = conn.execute("SELECT increment FROM slot WHERE id = ?", (slot_id,)).fetchone()
        assert row["increment"] is None  # untouched -- no partial write


class TestEditSlot:
    def _slot(self, conn: sqlite3.Connection, client) -> tuple[int, int]:
        _, card_id = _program_and_card(conn, client)
        exercise_id = _make_exercise(conn)
        slot_id = client.post(
            f"/cards/{card_id}/slots", json={"exercise_id": exercise_id, **_BASE_PRESCRIPTION}
        ).json()["id"]
        return card_id, slot_id

    def test_edit_slot_updates_only_supplied_field(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        _, slot_id = self._slot(conn, client)
        response = client.patch(f"/slots/{slot_id}", json={"load": 225})
        assert response.status_code == 200
        row = conn.execute("SELECT * FROM slot WHERE id = ?", (slot_id,)).fetchone()
        assert row["load"] == 225
        assert row["target_sets"] == 3
        assert row["rep_lo"] == 8
        assert row["rep_hi"] == 12

    def test_edit_slot_rejects_a_float_load(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        _, slot_id = self._slot(conn, client)
        response = client.patch(f"/slots/{slot_id}", json={"load": 22.5})
        assert response.status_code == 400
        assert conn.execute(
            "SELECT load FROM slot WHERE id = ?", (slot_id,)
        ).fetchone()["load"] == 135  # untouched

    def test_edit_slot_rejects_a_boolean_load(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        _, slot_id = self._slot(conn, client)
        response = client.patch(f"/slots/{slot_id}", json={"load": True})
        assert response.status_code == 400

    def test_edit_slot_with_empty_body_refuses_rather_than_false_success(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        _, slot_id = self._slot(conn, client)
        response = client.patch(f"/slots/{slot_id}", json={})
        assert response.status_code == 400

    def test_edit_slot_refuses_a_field_belonging_to_a_different_kind(
        self, conn: sqlite3.Connection, client_factory
    ):
        """The exact shape named in the phase brief: a Program-only field
        sent to a Slot's PATCH must be refused before any handler code
        runs, via the per-kind Pydantic model's `extra="forbid"`."""
        client = client_factory(today=date(2026, 1, 1))
        _, slot_id = self._slot(conn, client)
        response = client.patch(f"/slots/{slot_id}", json={"target_date": 1})
        assert response.status_code == 422

    def test_edit_slot_refuses_the_whole_request_even_mixed_with_a_legal_field(
        self, conn: sqlite3.Connection, client_factory
    ):
        """The dangerous shape ticket 32's own postmortem describes: a
        foreign field mixed with a legal one. If the whitelist were
        "ignore extras" instead of `extra="forbid"`, `target_date` would
        be silently dropped and `load` alone would apply -- a real write,
        with zero indication the other half of the request vanished. The
        whole request must be refused, and the previously-stored `load`
        must be untouched."""
        client = client_factory(today=date(2026, 1, 1))
        _, slot_id = self._slot(conn, client)
        response = client.patch(f"/slots/{slot_id}", json={"target_date": 1, "load": 999})
        assert response.status_code == 422
        assert conn.execute(
            "SELECT load FROM slot WHERE id = ?", (slot_id,)
        ).fetchone()["load"] == 135  # untouched -- no partial, silent write

    def test_edit_slot_404s_for_unknown_id(self, conn: sqlite3.Connection, client_factory):
        client = client_factory()
        response = client.patch("/slots/999999", json={"load": 100})
        assert response.status_code == 404

    def test_edit_slot_validates_the_resulting_rep_range(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        _, slot_id = self._slot(conn, client)
        # rep_hi alone, below the STORED rep_lo (8) -- must be caught.
        response = client.patch(f"/slots/{slot_id}", json={"rep_hi": 5})
        assert response.status_code == 400


class TestDeleteAndReorderSlot:
    def test_delete_slot_is_soft(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        _, card_id = _program_and_card(conn, client)
        exercise_id = _make_exercise(conn)
        slot_id = client.post(
            f"/cards/{card_id}/slots", json={"exercise_id": exercise_id, **_BASE_PRESCRIPTION}
        ).json()["id"]
        client.post(  # a Card's last Slot stays (153 D6)
            f"/cards/{card_id}/slots", json={"exercise_id": _make_exercise(conn, "row"), **_BASE_PRESCRIPTION}
        )
        response = client.delete(f"/slots/{slot_id}")
        assert response.status_code == 204
        assert conn.execute(
            "SELECT deleted_at FROM slot WHERE id = ?", (slot_id,)
        ).fetchone()["deleted_at"] is not None

    def test_delete_slot_404s_for_unknown_id(self, conn: sqlite3.Connection, client_factory):
        client = client_factory()
        response = client.delete("/slots/999999")
        assert response.status_code == 404

    def test_reorder_slots(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        _, card_id = _program_and_card(conn, client)
        exercise_id = _make_exercise(conn)
        other_id = _make_exercise(conn, "row")  # one live Slot per exercise (153 D5)
        slot_a = client.post(
            f"/cards/{card_id}/slots", json={"exercise_id": exercise_id, **_BASE_PRESCRIPTION}
        ).json()["id"]
        slot_b = client.post(
            f"/cards/{card_id}/slots", json={"exercise_id": other_id, **_BASE_PRESCRIPTION}
        ).json()["id"]
        response = client.put(
            f"/cards/{card_id}/slots/order", json={"slot_ids": [slot_b, slot_a]}
        )
        assert response.status_code == 200
        rows = conn.execute(
            "SELECT id FROM slot WHERE card_id = ? ORDER BY position", (card_id,)
        ).fetchall()
        assert [r["id"] for r in rows] == [slot_b, slot_a]

    def test_reorder_slots_rejects_a_partial_set(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        _, card_id = _program_and_card(conn, client)
        exercise_id = _make_exercise(conn)
        other_id = _make_exercise(conn, "row")  # one live Slot per exercise (153 D5)
        slot_a = client.post(
            f"/cards/{card_id}/slots", json={"exercise_id": exercise_id, **_BASE_PRESCRIPTION}
        ).json()["id"]
        client.post(
            f"/cards/{card_id}/slots", json={"exercise_id": other_id, **_BASE_PRESCRIPTION}
        )
        response = client.put(
            f"/cards/{card_id}/slots/order", json={"slot_ids": [slot_a]}
        )
        assert response.status_code == 400

    def test_reorder_slots_404s_for_unknown_card(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory()
        response = client.put("/cards/999999/slots/order", json={"slot_ids": []})
        assert response.status_code == 404
