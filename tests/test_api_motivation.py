"""`GET /motivation` and `PATCH /motivation/{id}` (`api_routes/motivation.py`)
-- the curation surface's read/write pair."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi.testclient import TestClient

from core.motivation import add_clip, add_quote, record_shown

TODAY = date(2026, 6, 15)


def test_list_returns_a_quote_with_honest_empty_tags(conn: sqlite3.Connection, client_factory):
    motivation_id = add_quote(conn, "Discipline equals freedom", caption="Jocko")
    client: TestClient = client_factory(today=TODAY)

    items = client.get("/motivation").json()
    assert len(items) == 1
    item = items[0]
    assert item["id"] == motivation_id
    assert item["kind"] == "quote"
    assert item["text"] == "Discipline equals freedom"
    assert item["caption"] == "Jocko"
    # ⚠️ No `tags` column exists on `motivation` -- always the honest
    # empty list, never fabricated (see api_routes/motivation.py).
    assert item["tags"] == []
    assert item["shown_count"] == 0
    assert item["last_shown_on"] is None
    assert item["retired"] is False


def test_list_returns_a_clip_with_clip_type_and_no_text_field(
    conn: sqlite3.Connection, client_factory
):
    motivation_id = add_clip(conn, "video", "file123")
    client: TestClient = client_factory(today=TODAY)

    item = client.get("/motivation").json()[0]
    assert item["id"] == motivation_id
    assert item["kind"] == "clip"
    assert item["clip_type"] == "video"
    assert "text" not in item


def test_shown_count_and_last_shown_on_are_folded_not_stored(
    conn: sqlite3.Connection, client_factory
):
    motivation_id = add_quote(conn, "Show up")
    record_shown(conn, motivation_id, slot="checkin", shown_at="2026-06-10T08:00:00.000Z")
    record_shown(conn, motivation_id, slot="last_call", shown_at="2026-06-12T20:00:00.000Z")

    client: TestClient = client_factory(today=TODAY)
    item = client.get("/motivation").json()[0]
    assert item["shown_count"] == 2
    assert item["last_shown_on"] == "2026-06-12T20:00:00.000Z"


def test_retiring_removes_the_item_from_the_live_list_without_deleting_the_row(
    conn: sqlite3.Connection, client_factory
):
    motivation_id = add_quote(conn, "Retire me")
    client: TestClient = client_factory(today=TODAY)

    response = client.patch(f"/motivation/{motivation_id}", json={"retired": True})
    assert response.status_code == 200
    assert response.json() == {"ok": True}

    assert client.get("/motivation").json() == []
    # The row itself is untouched -- only `retired_at` was set.
    row = conn.execute("SELECT * FROM motivation WHERE id = ?", (motivation_id,)).fetchone()
    assert row is not None
    assert row["retired_at"] is not None
    assert row["body"] == "Retire me"


def test_editing_text_and_caption(conn: sqlite3.Connection, client_factory):
    motivation_id = add_quote(conn, "Old text", caption="Old caption")
    client: TestClient = client_factory(today=TODAY)

    response = client.patch(
        f"/motivation/{motivation_id}",
        json={"text": "New text", "caption": "New caption"},
    )
    assert response.status_code == 200

    item = client.get("/motivation").json()[0]
    assert item["text"] == "New text"
    assert item["caption"] == "New caption"


def test_editing_text_on_a_clip_is_rejected(conn: sqlite3.Connection, client_factory):
    motivation_id = add_clip(conn, "voice", "file456")
    client: TestClient = client_factory(today=TODAY)

    response = client.patch(f"/motivation/{motivation_id}", json={"text": "not allowed"})
    assert response.status_code == 400


def test_editing_tags_is_refused_not_silently_dropped(conn: sqlite3.Connection, client_factory):
    motivation_id = add_quote(conn, "Tag me")
    client: TestClient = client_factory(today=TODAY)

    response = client.patch(f"/motivation/{motivation_id}", json={"tags": ["grit"]})
    assert response.status_code == 501


def test_patching_an_unknown_id_is_404(conn: sqlite3.Connection, client_factory):
    client: TestClient = client_factory(today=TODAY)
    response = client.patch("/motivation/999999", json={"retired": True})
    assert response.status_code == 404
