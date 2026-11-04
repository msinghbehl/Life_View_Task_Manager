"""`scripts/repair_114_due_date_set_at.py` corrects exactly the 114 signature."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "repair_114", Path(__file__).resolve().parent.parent / "scripts" / "repair_114_due_date_set_at.py"
)
repair = importlib.util.module_from_spec(_spec)
sys.modules["repair_114"] = repair  # dataclasses resolve their module through sys.modules
_spec.loader.exec_module(repair)


def _task(conn, created_at: str, set_at: str, effective_from: str) -> int:
    area = conn.execute("SELECT id FROM area WHERE label = 'Work'").fetchone()["id"]
    item_id = conn.execute(
        "INSERT INTO item (kind, body, area_id, status, created_at, due_date, due_date_set_at, source) "
        "VALUES ('Task', 'x', ?, 'Open', ?, '2026-09-20', ?, 'web')",
        (area, created_at, set_at),
    ).lastrowid
    conn.execute(
        "INSERT INTO task_due_date_version (item_id, due_date, effective_from) VALUES (?, '2026-09-20', ?)",
        (item_id, effective_from),
    )
    return item_id


def test_an_evening_capture_stamped_with_the_utc_day_is_moved_to_the_pacific_day(conn):
    # 2026-09-13T01:10Z is 18:10 on Sep 12 Pacific.
    bad = _task(conn, "2026-09-13T01:10:04.143Z", "2026-09-13", "2026-09-13")
    fixes = repair.find_fixes(conn)
    assert [(f.item_id, f.utc_day, f.pacific_day) for f in fixes] == [(bad, "2026-09-13", "2026-09-12")]
    repair.apply_fixes(conn, fixes)
    assert conn.execute("SELECT due_date_set_at FROM item WHERE id = ?", (bad,)).fetchone()[0] == "2026-09-12"
    assert conn.execute(
        "SELECT effective_from FROM task_due_date_version WHERE item_id = ?", (bad,)
    ).fetchone()[0] == "2026-09-12"
    assert repair.find_fixes(conn) == []  # idempotent


def test_a_daytime_capture_and_an_already_correct_evening_one_are_untouched(conn):
    _task(conn, "2026-09-13T18:00:00.000Z", "2026-09-13", "2026-09-13")  # 11:00 PT, same day
    _task(conn, "2026-09-13T01:10:04.143Z", "2026-09-12", "2026-09-12")  # already Pacific
    assert repair.find_fixes(conn) == []
