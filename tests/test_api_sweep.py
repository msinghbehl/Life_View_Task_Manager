"""`POST /sweep/preview`, `/sweep/apply`, `/sweep/undo` -- closes the gap
`web/src/lib/curationApi.ts::sweepApi`/`SweepPreview.tsx` were built against
before any of these three routes existed (ticket 18 D2; 05 D7)."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi.testclient import TestClient

from core.areas import create_area, get_unsorted_area
from core.items import Kind, create_item
from core.sources import Source

TODAY = date(2026, 8, 20)


def _all_ids(preview: dict) -> list[int]:
    """Every proposed row's id -- the "I ticked all of them" case.
    Selection is opt-IN per item (see `core.sweep_apply.apply_sweep`)."""
    return [item["id"] for group in preview["groups"] for item in group["items"]]


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _reading_area(conn: sqlite3.Connection) -> int:
    return create_area(conn, "Reading", "Books, articles and anything read for its own sake.")


def _item_area(conn: sqlite3.Connection, item_id: int) -> int:
    return conn.execute("SELECT area_id FROM item WHERE id = ?", (item_id,)).fetchone()["area_id"]


def test_preview_groups_by_source_area_matching_ui_contract(
    conn: sqlite3.Connection, client_factory
):
    reading_id = _reading_area(conn)
    personal_id = _area_id(conn, "Personal")
    leisure_id = _area_id(conn, "Leisure")
    create_item(conn, Kind.NOTE, "Reading list one", personal_id, source=Source.SCRIPT)
    create_item(conn, Kind.NOTE, "Reading list two", personal_id, source=Source.SCRIPT)
    create_item(conn, Kind.NOTE, "Reading nook ideas", leisure_id, source=Source.SCRIPT)

    client: TestClient = client_factory(today=TODAY)
    response = client.post("/sweep/preview", json={"to_area_id": reading_id})
    assert response.status_code == 200
    body = response.json()

    assert isinstance(body["batch_id"], str)
    assert body["total_items"] == 3
    groups = {g["from_area_id"]: g for g in body["groups"]}
    assert groups[personal_id]["count"] == 2
    assert groups[personal_id]["to_area_name"] == "Reading"
    assert groups[leisure_id]["count"] == 1
    for group in body["groups"]:
        assert len(group["items"]) == group["count"]
        for item in group["items"]:
            assert {"id", "name", "xp"} <= item.keys()


def test_preview_rejects_unsorted_as_destination(conn: sqlite3.Connection, client_factory):
    unsorted_id = get_unsorted_area(conn)["id"]
    client: TestClient = client_factory(today=TODAY)
    response = client.post("/sweep/preview", json={"to_area_id": unsorted_id})
    assert response.status_code == 400


def test_preview_rejects_unknown_destination(client_factory):
    client: TestClient = client_factory(today=TODAY)
    response = client.post("/sweep/preview", json={"to_area_id": 999_999})
    assert response.status_code == 400


def test_apply_moves_only_the_ticked_items(conn: sqlite3.Connection, client_factory):
    reading_id = _reading_area(conn)
    personal_id = _area_id(conn, "Personal")
    leisure_id = _area_id(conn, "Leisure")
    personal_item = create_item(conn, Kind.NOTE, "Reading list", personal_id, source=Source.SCRIPT)
    leisure_item = create_item(conn, Kind.NOTE, "Reading nook ideas", leisure_id, source=Source.SCRIPT)

    client: TestClient = client_factory(today=TODAY)
    preview = client.post("/sweep/preview", json={"to_area_id": reading_id}).json()

    ticked = [
        item["id"]
        for group in preview["groups"]
        for item in group["items"]
        if group["from_area_id"] == personal_id
    ]
    response = client.post(
        "/sweep/apply",
        json={"batch_id": preview["batch_id"], "selected_item_ids": ticked},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["moved"] == 1

    assert _item_area(conn, personal_item) == reading_id
    assert _item_area(conn, leisure_item) == leisure_id


def test_applying_twice_does_not_double_move(conn: sqlite3.Connection, client_factory):
    reading_id = _reading_area(conn)
    personal_id = _area_id(conn, "Personal")
    create_item(conn, Kind.NOTE, "Reading list", personal_id, source=Source.SCRIPT)

    client: TestClient = client_factory(today=TODAY)
    preview = client.post("/sweep/preview", json={"to_area_id": reading_id}).json()

    first = client.post(
        "/sweep/apply", json={"batch_id": preview["batch_id"], "selected_item_ids": _all_ids(preview)}
    ).json()
    second = client.post(
        "/sweep/apply", json={"batch_id": preview["batch_id"], "selected_item_ids": _all_ids(preview)}
    ).json()

    assert first["moved"] == 1
    assert second["moved"] == 0


def test_undo_returns_every_item_to_its_own_original_area(
    conn: sqlite3.Connection, client_factory
):
    reading_id = _reading_area(conn)
    personal_id = _area_id(conn, "Personal")
    leisure_id = _area_id(conn, "Leisure")
    personal_item = create_item(conn, Kind.NOTE, "Reading list", personal_id, source=Source.SCRIPT)
    leisure_item = create_item(conn, Kind.NOTE, "Reading nook ideas", leisure_id, source=Source.SCRIPT)

    client: TestClient = client_factory(today=TODAY)
    preview = client.post("/sweep/preview", json={"to_area_id": reading_id}).json()
    client.post(
        "/sweep/apply", json={"batch_id": preview["batch_id"], "selected_item_ids": _all_ids(preview)}
    )
    assert _item_area(conn, personal_item) == reading_id
    assert _item_area(conn, leisure_item) == reading_id

    response = client.post("/sweep/undo", json={"batch_id": preview["batch_id"]})
    assert response.status_code == 200
    assert response.json() == {"ok": True}

    # Each item lands back where it actually came from -- not merely
    # "some shared Area" (the brief's own required test).
    assert _item_area(conn, personal_item) == personal_id
    assert _item_area(conn, leisure_item) == leisure_id


def test_undoing_twice_is_safe(conn: sqlite3.Connection, client_factory):
    reading_id = _reading_area(conn)
    personal_id = _area_id(conn, "Personal")
    item_id = create_item(conn, Kind.NOTE, "Reading list", personal_id, source=Source.SCRIPT)

    client: TestClient = client_factory(today=TODAY)
    preview = client.post("/sweep/preview", json={"to_area_id": reading_id}).json()
    client.post(
        "/sweep/apply", json={"batch_id": preview["batch_id"], "selected_item_ids": _all_ids(preview)}
    )

    first = client.post("/sweep/undo", json={"batch_id": preview["batch_id"]})
    second = client.post("/sweep/undo", json={"batch_id": preview["batch_id"]})
    assert first.status_code == 200
    assert second.status_code == 200
    assert _item_area(conn, item_id) == personal_id


def test_preview_change_since_shown_is_not_force_moved_on_apply(
    conn: sqlite3.Connection, client_factory
):
    """The staleness rule: an item the preview showed sitting in Personal,
    hand-corrected to Leisure before Apply is ever clicked, must not be
    swept into Reading -- the human never approved that move happening
    from wherever it ended up."""
    reading_id = _reading_area(conn)
    personal_id = _area_id(conn, "Personal")
    leisure_id = _area_id(conn, "Leisure")
    item_id = create_item(conn, Kind.NOTE, "Reading list", personal_id, source=Source.SCRIPT)

    client: TestClient = client_factory(today=TODAY)
    preview = client.post("/sweep/preview", json={"to_area_id": reading_id}).json()

    conn.execute("UPDATE item SET area_id = ? WHERE id = ?", (leisure_id, item_id))
    conn.commit()

    response = client.post(
        "/sweep/apply", json={"batch_id": preview["batch_id"], "selected_item_ids": _all_ids(preview)}
    )
    assert response.json()["moved"] == 0
    assert _item_area(conn, item_id) == leisure_id


def test_apply_unknown_batch_returns_404(client_factory):
    client: TestClient = client_factory(today=TODAY)
    response = client.post(
        "/sweep/apply", json={"batch_id": "999999", "selected_item_ids": []}
    )
    assert response.status_code == 404


def test_undo_unknown_batch_returns_404(client_factory):
    client: TestClient = client_factory(today=TODAY)
    response = client.post("/sweep/undo", json={"batch_id": "999999"})
    assert response.status_code == 404
