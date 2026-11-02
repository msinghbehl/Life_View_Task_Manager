"""`POST/PATCH/DELETE /cards`, `/programs/{id}/cards` (ticket 107c) -- Card
routes over `core.training.programs`, split out of `tests/test_api_training_programs.py`
to stay under this project's ~300-line file convention, mirroring
`api_routes/training_programs.py`'s own Program/Card split."""
from __future__ import annotations

import sqlite3
from datetime import date


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


class TestCardCrud:
    def _program(self, conn: sqlite3.Connection, client) -> int:
        return client.post(
            "/programs", json={"area_id": _area_id(conn), "name": "PPL"}
        ).json()["id"]

    def test_create_card_appends_position_by_default(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        program_id = self._program(conn, client)
        card_a = client.post(f"/programs/{program_id}/cards", json={"name": "Push"}).json()["id"]
        card_b = client.post(f"/programs/{program_id}/cards", json={"name": "Pull"}).json()["id"]
        rows = conn.execute(
            "SELECT id, position FROM card WHERE program_id = ? ORDER BY position", (program_id,)
        ).fetchall()
        assert [r["id"] for r in rows] == [card_a, card_b]
        assert [r["position"] for r in rows] == [0, 1]

    def test_create_card_404s_for_unknown_program(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory()
        response = client.post("/programs/999999/cards", json={"name": "Push"})
        assert response.status_code == 404

    def test_create_card_rejects_a_boolean_position(
        self, conn: sqlite3.Connection, client_factory
    ):
        """`position` is typed `Any`, deliberately, so a JSON `true` reaches
        `core.training.slots._validate_position`'s own `isinstance(value, bool)`
        guard unchanged rather than being coerced to the int `1` by
        Pydantic's `int` field type first."""
        client = client_factory(today=date(2026, 1, 1))
        program_id = self._program(conn, client)
        response = client.post(
            f"/programs/{program_id}/cards", json={"name": "Push", "position": True}
        )
        assert response.status_code == 400

    def test_edit_card_name(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        program_id = self._program(conn, client)
        card_id = client.post(f"/programs/{program_id}/cards", json={"name": "Push"}).json()["id"]
        response = client.patch(f"/cards/{card_id}", json={"name": "Push Day"})
        assert response.status_code == 200
        assert conn.execute(
            "SELECT name FROM card WHERE id = ?", (card_id,)
        ).fetchone()["name"] == "Push Day"

    def test_edit_card_with_empty_body_refuses(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        program_id = self._program(conn, client)
        card_id = client.post(f"/programs/{program_id}/cards", json={"name": "Push"}).json()["id"]
        response = client.patch(f"/cards/{card_id}", json={})
        assert response.status_code == 400

    def test_edit_card_404s_for_unknown_id(self, conn: sqlite3.Connection, client_factory):
        client = client_factory()
        response = client.patch("/cards/999999", json={"name": "x"})
        assert response.status_code == 404

    def test_delete_card_404s_for_unknown_id(self, conn: sqlite3.Connection, client_factory):
        client = client_factory()
        response = client.delete("/cards/999999")
        assert response.status_code == 404

    def test_delete_card_is_soft(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        program_id = self._program(conn, client)
        card_id = client.post(f"/programs/{program_id}/cards", json={"name": "Push"}).json()["id"]
        response = client.delete(f"/cards/{card_id}")
        assert response.status_code == 204
        assert conn.execute(
            "SELECT deleted_at FROM card WHERE id = ?", (card_id,)
        ).fetchone()["deleted_at"] is not None

    def test_reorder_cards(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        program_id = self._program(conn, client)
        card_a = client.post(f"/programs/{program_id}/cards", json={"name": "A"}).json()["id"]
        card_b = client.post(f"/programs/{program_id}/cards", json={"name": "B"}).json()["id"]
        response = client.put(
            f"/programs/{program_id}/cards/order", json={"card_ids": [card_b, card_a]}
        )
        assert response.status_code == 200
        rows = conn.execute(
            "SELECT id FROM card WHERE program_id = ? ORDER BY position", (program_id,)
        ).fetchall()
        assert [r["id"] for r in rows] == [card_b, card_a]

    def test_reorder_cards_rejects_a_partial_set(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        program_id = self._program(conn, client)
        card_a = client.post(f"/programs/{program_id}/cards", json={"name": "A"}).json()["id"]
        client.post(f"/programs/{program_id}/cards", json={"name": "B"})
        response = client.put(
            f"/programs/{program_id}/cards/order", json={"card_ids": [card_a]}
        )
        assert response.status_code == 400

    def test_reorder_cards_404s_for_unknown_program(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory()
        response = client.put("/programs/999999/cards/order", json={"card_ids": []})
        assert response.status_code == 404
