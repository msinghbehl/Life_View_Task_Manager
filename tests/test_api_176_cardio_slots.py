"""Ticket 176 D1/D2/D6: the cardio Exercise and cardio Slot routes, and the
cardio Slots on the two reads that preview a Card (`GET /programs/{id}/next`
and `GET /sessions/today`'s preview)."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.training.cardio_slots import create_cardio_slot
from core.training.programs import create_card, create_program
from core.training.slots import create_slot

TODAY = date(2026, 3, 2)


def _exercise(conn: sqlite3.Connection, slug: str, kind: str) -> int:
    eid = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json, kind) "
        "VALUES (?, ?, 'beginner', '[]', '[]', ?)",
        (slug, slug.replace("-", " ").title(), kind),
    ).lastrowid
    conn.commit()
    return eid


@pytest.fixture
def gym(conn: sqlite3.Connection, client_factory) -> dict:
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    program = create_program(conn, area, "P", today=date(2020, 1, 1))
    card = create_card(conn, program, "A")
    bench = _exercise(conn, "bench", "strength")
    create_slot(conn, card, bench, 3, 8, 12, 1350)
    return {
        "client": client_factory(today=TODAY), "conn": conn, "program": program, "card": card,
        "bench": bench, "bike": _exercise(conn, "stationary-bike", "cardio"),
        "row": _exercise(conn, "rowing-machine", "cardio"),
    }


def _slot_row(conn: sqlite3.Connection, slot_id: int) -> sqlite3.Row:
    return conn.execute("SELECT * FROM cardio_slot WHERE id = ?", (slot_id,)).fetchone()


def _add(gym: dict, **body) -> object:
    payload = {"exercise_id": gym["bike"], "min_lo": 25, "min_hi": 35, "zone": 2, **body}
    return gym["client"].post(f"/cards/{gym['card']}/cardio-slots", json=payload)


class TestExerciseRoutes:
    def test_kind_cardio_lists_only_cardio(self, gym):
        names = [e["name"] for e in gym["client"].get("/exercises?kind=cardio").json()["items"]]
        assert sorted(names) == ["Rowing Machine", "Stationary Bike"]

    def test_default_stays_strength(self, gym):
        names = [e["name"] for e in gym["client"].get("/exercises").json()["items"]]
        assert names == ["Bench"]

    def test_an_off_list_kind_is_a_400(self, gym):
        assert gym["client"].get("/exercises?kind=yoga").status_code == 400

    def test_add_your_own_cardio(self, gym):
        response = gym["client"].post("/exercises/cardio", json={"name": "Outdoor Run", "equipment": None})
        assert response.status_code == 201
        row = gym["conn"].execute("SELECT * FROM exercise WHERE id = ?", (response.json()["id"],)).fetchone()
        assert (row["name"], row["kind"], row["added_by"], row["slug"]) == (
            "Outdoor Run", "cardio", "user", "user-outdoor-run")
        listed = gym["client"].get("/exercises?kind=cardio&q=run").json()["items"]
        assert [e["name"] for e in listed] == ["Outdoor Run"]

    def test_a_duplicate_and_a_bad_equipment_are_refused(self, gym):
        gym["client"].post("/exercises/cardio", json={"name": "Swim", "equipment": None})
        again = gym["client"].post("/exercises/cardio", json={"name": "swim", "equipment": None})
        assert again.status_code == 400 and "already exists" in again.json()["detail"]
        bad = gym["client"].post("/exercises/cardio", json={"name": "Hike", "equipment": "boots"})
        assert bad.status_code == 400

    def test_an_unknown_key_is_a_422(self, gym):
        response = gym["client"].post("/exercises/cardio", json={"name": "Hike", "equipment": None, "kind": "strength"})
        assert response.status_code == 422


class TestCreateCardioSlot:
    def test_writes_the_row(self, gym):
        response = _add(gym, increment=0, notes="4 x 4 min hard")
        assert response.status_code == 201
        row = _slot_row(gym["conn"], response.json()["id"])
        assert (row["card_id"], row["exercise_id"], row["min_lo"], row["min_hi"], row["zone"],
                row["increment"], row["notes"], row["position"]) == (
            gym["card"], gym["bike"], 25, 35, 2, 0, "4 x 4 min hard", 0)

    def test_a_strength_exercise_is_refused(self, gym):
        response = _add(gym, exercise_id=gym["bench"])
        assert response.status_code == 400 and "strength Slot" in response.json()["detail"]

    def test_a_second_slot_of_one_exercise_is_a_409(self, gym):
        _add(gym)
        assert _add(gym).status_code == 409

    @pytest.mark.parametrize("body", [{"min_lo": 0}, {"min_hi": 20}, {"zone": 6}, {"min_lo": True}, {"increment": -1}])
    def test_a_bad_prescription_is_a_400(self, gym, body):
        assert _add(gym, **body).status_code == 400

    def test_a_missing_card_is_a_404(self, gym):
        response = gym["client"].post("/cards/999/cardio-slots", json={
            "exercise_id": gym["bike"], "min_lo": 25, "min_hi": 35, "zone": 2})
        assert response.status_code == 404


class TestEditCardioSlot:
    def test_edits_only_what_was_sent(self, gym):
        slot = _add(gym, increment=10, notes="easy").json()["id"]
        response = gym["client"].patch(f"/cardio-slots/{slot}", json={"zone": 3, "min_hi": 40})
        assert response.status_code == 200
        row = _slot_row(gym["conn"], slot)
        assert (row["zone"], row["min_lo"], row["min_hi"], row["increment"], row["notes"]) == (3, 25, 40, 10, "easy")

    def test_an_explicit_null_clears_increment_and_notes(self, gym):
        slot = _add(gym, increment=10, notes="easy").json()["id"]
        gym["client"].patch(f"/cardio-slots/{slot}", json={"increment": None, "notes": None})
        row = _slot_row(gym["conn"], slot)
        assert (row["increment"], row["notes"]) == (None, None)

    def test_an_edit_that_changes_nothing_is_refused(self, gym):
        slot = _add(gym).json()["id"]
        response = gym["client"].patch(f"/cardio-slots/{slot}", json={"zone": 2})
        assert response.status_code == 400 and "change nothing" in response.json()["detail"]

    def test_swapping_to_a_strength_exercise_is_refused(self, gym):
        slot = _add(gym).json()["id"]
        assert gym["client"].patch(f"/cardio-slots/{slot}", json={"exercise_id": gym["bench"]}).status_code == 400

    def test_a_missing_slot_is_a_404(self, gym):
        assert gym["client"].patch("/cardio-slots/999", json={"zone": 3}).status_code == 404


class TestDeleteAndReorder:
    def test_delete_soft_deletes(self, gym):
        slot = _add(gym).json()["id"]
        assert gym["client"].delete(f"/cardio-slots/{slot}").status_code == 204
        assert _slot_row(gym["conn"], slot)["deleted_at"] is not None
        assert gym["client"].delete(f"/cardio-slots/{slot}").status_code == 400

    def test_delete_a_missing_slot_is_a_404(self, gym):
        assert gym["client"].delete("/cardio-slots/999").status_code == 404

    def test_reorder(self, gym):
        bike = _add(gym).json()["id"]
        row = _add(gym, exercise_id=gym["row"]).json()["id"]
        response = gym["client"].put(f"/cards/{gym['card']}/cardio-slots/order", json={"slot_ids": [row, bike]})
        assert response.status_code == 200
        assert (_slot_row(gym["conn"], row)["position"], _slot_row(gym["conn"], bike)["position"]) == (0, 1)

    def test_reorder_with_the_wrong_ids_is_a_400(self, gym):
        _add(gym)
        assert gym["client"].put(f"/cards/{gym['card']}/cardio-slots/order", json={"slot_ids": [999]}).status_code == 400


class TestPreviews:
    def test_program_next_lists_each_cards_cardio_after_its_slots(self, gym):
        create_cardio_slot(gym["conn"], gym["card"], gym["bike"], 25, 35, 2, notes="easy spin")
        card = gym["client"].get(f"/programs/{gym['program']}/next").json()["cards"][0]
        assert [s["exercise_id"] for s in card["slots"]] == [gym["bench"]]
        assert [(c["exercise_name"], c["min_lo"], c["min_hi"], c["zone"], c["notes"]) for c in card["cardio_slots"]] == [
            ("Stationary Bike", 25, 35, 2, "easy spin")]

    def test_the_today_preview_lists_the_cards_cardio(self, gym):
        create_cardio_slot(gym["conn"], gym["card"], gym["bike"], 25, 35, 2)
        body = gym["client"].get(f"/sessions/today?program_id={gym['program']}").json()
        assert body["status"] == "preview"
        assert [(c["exercise_name"], c["zone"]) for c in body["cardio_slots"]] == [("Stationary Bike", 2)]

    def test_a_deleted_cardio_slot_is_not_previewed(self, gym):
        slot = create_cardio_slot(gym["conn"], gym["card"], gym["bike"], 25, 35, 2)
        gym["client"].delete(f"/cardio-slots/{slot}")
        assert gym["client"].get(f"/sessions/today?program_id={gym['program']}").json()["cardio_slots"] == []
