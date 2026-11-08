"""Ticket 129 -- the load you earned opens your next Session.

Covers the spec's fourteen tests (`updates/in-progress/129-...md`, "Tests").
Test numbers in each docstring match the spec's numbering. Mutations named
in a docstring were hand-applied to the source, run against this file, and
reverted with `cmp` -- see the ticket's final report.

Barbell increments are 50 (5 lb, LVTM-0007). A Session earns +1 increment on
RIR 1 (1-2 left) and +2 on RIR 3 (3+ left); RIR 2 is not a recordable value
(`core.training.progression_rule._validate_rir`), so every "earned" Session
here uses RIR 3, which is the only one that moves 135 lb to 145 lb.
"""
from __future__ import annotations

import sqlite3
import shutil
from datetime import date
from pathlib import Path

from core.db import MIGRATIONS_DIR, connect, run_migrations
from core.sources import Source
from core.training.block_review_diff import apply_program_diff, build_program_diff
from core.training.prescription import next_prescription
from core.training.progression import progress_for_slot, stall
from core.training.programs import create_card, create_program
from core.training.session_log import log_set, session_detail, set_rir
from core.training.sessions import finish_session, open_session, void_session
from core.training.slots import create_slot, edit_slot, get_slot_or_raise

_ESTABLISHED = date(2020, 1, 1)
_TODAY = date(2030, 1, 1)
_exercise_slug_counter = 0


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _make_exercise(conn: sqlite3.Connection, *, equipment: str | None = "barbell") -> int:
    global _exercise_slug_counter
    _exercise_slug_counter += 1
    slug = f"ticket129_exercise_{_exercise_slug_counter}"
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
        "VALUES (?, ?, ?, 'beginner', '[]', '[]')",
        (slug, slug.replace("_", " ").title(), equipment),
    )
    conn.commit()
    return cursor.lastrowid


def _program_with_slot(
    conn: sqlite3.Connection,
    *,
    equipment: str | None = "barbell",
    target_sets: int = 3,
    rep_lo: int = 8,
    rep_hi: int = 12,
    load: int = 1350,
) -> tuple[int, int, int]:
    """`(program_id, card_id, slot_id)` -- a single-card, single-slot Program.
    Default is 3 x 8-12 at 135 lb on a barbell."""
    exercise_id = _make_exercise(conn, equipment=equipment)
    program_id = create_program(conn, _area_id(conn), "Test Program", today=_ESTABLISHED)
    card_id = create_card(conn, program_id, "Card A")
    slot_id = create_slot(conn, card_id, exercise_id, target_sets, rep_lo, rep_hi, load)
    return program_id, card_id, slot_id


def _open(conn: sqlite3.Connection, program_id: int, occurred_on: date) -> tuple[int, sqlite3.Row]:
    """Opens a Session and returns `(session_id, its single prescribed_set row)`."""
    session_id = open_session(conn, program_id, occurred_on, source=Source.SCRIPT)
    ps = session_detail(conn, session_id)["exercises"][0]["prescribed_set"]
    return session_id, ps


def _run_session(
    conn: sqlite3.Connection,
    program_id: int,
    occurred_on: date,
    *,
    sets: list[int],
    rir: int | None = None,
    finish: bool = True,
) -> int:
    """Opens a Session, logs `sets` (rep counts) at the prescribed load, optionally
    sets RIR, optionally finishes it. Returns the session id."""
    session_id, ps = _open(conn, program_id, occurred_on)
    for reps in sets:
        log_set(conn, session_id, ps["id"], reps, ps["load"], source=Source.SCRIPT)
    if rir is not None:
        set_rir(conn, session_id, ps["id"], rir)
    if finish:
        finish_session(conn, session_id, today=_TODAY)
    return session_id


def _load_of_next_open(conn: sqlite3.Connection, program_id: int, occurred_on: date) -> int:
    _, ps = _open(conn, program_id, occurred_on)
    return ps["load"]


# ---------------------------------------------------------------------------
# 1. Finish a Session at 3 x 12 at 135 lb with RIR 3 -> the next freezes 145 lb.
# ---------------------------------------------------------------------------


def test_01_earned_load_is_frozen_into_the_next_session_and_slot_is_untouched(
    conn: sqlite3.Connection,
):
    """Mutant (a): `open_session` freezes the raw Slot values -> the 145 assertion
    fails (gets 135)."""
    program_id, _, slot_id = _program_with_slot(conn)
    _run_session(conn, program_id, date(2026, 1, 1), sets=[12, 12, 12], rir=3)

    assert _load_of_next_open(conn, program_id, date(2026, 1, 8)) == 1450  # 145 lb
    assert get_slot_or_raise(conn, slot_id)["load"] == 1350  # 135 lb, never written


# ---------------------------------------------------------------------------
# 2. A held Session (one set short) -> next opens at the same frozen load.
# ---------------------------------------------------------------------------


def test_02_a_held_session_reopens_at_the_same_frozen_load(conn: sqlite3.Connection):
    program_id, _, _ = _program_with_slot(conn)
    _run_session(conn, program_id, date(2026, 1, 1), sets=[12, 12, 12], rir=3)  # earns 145
    _run_session(conn, program_id, date(2026, 1, 8), sets=[12, 12], rir=3)  # one set short

    assert _load_of_next_open(conn, program_id, date(2026, 1, 15)) == 1450


# ---------------------------------------------------------------------------
# 3. A 128-incomplete Session (cut short) -> next opens unchanged.
# ---------------------------------------------------------------------------


def test_03_an_incomplete_session_never_advances_the_next_load(conn: sqlite3.Connection):
    program_id, _, _ = _program_with_slot(conn)
    _run_session(conn, program_id, date(2026, 1, 1), sets=[12, 12, 12], rir=3)  # earns 145
    _run_session(conn, program_id, date(2026, 1, 8), sets=[12], rir=3)  # cut short after 1 set

    assert _load_of_next_open(conn, program_id, date(2026, 1, 15)) == 1450


# ---------------------------------------------------------------------------
# 4. A chain: 135 -> earn -> 145 -> earn -> 155 across Sessions; the Slot never written.
# ---------------------------------------------------------------------------


def test_04_chain_of_earned_loads_never_writes_the_slot(conn: sqlite3.Connection):
    program_id, _, slot_id = _program_with_slot(conn)
    _run_session(conn, program_id, date(2026, 1, 1), sets=[12, 12, 12], rir=3)
    assert _load_of_next_open(conn, program_id, date(2026, 1, 8)) == 1450

    _run_session(conn, program_id, date(2026, 1, 8), sets=[12, 12, 12], rir=3)
    assert _load_of_next_open(conn, program_id, date(2026, 1, 15)) == 1550  # 155 lb

    slot = get_slot_or_raise(conn, slot_id)
    assert slot["load"] == 1350
    assert slot["seeded_after_session_id"] == 0


# ---------------------------------------------------------------------------
# 5. Hand edit after a Session: earn at 135, then edit load to 1000 -> next opens 1000.
# ---------------------------------------------------------------------------


def test_05_a_hand_edit_after_an_earn_reseeds_the_next_session(conn: sqlite3.Connection):
    """Mutant (b): drop the `s.id > seeded_after_session_id` floor -> gets 145."""
    program_id, _, slot_id = _program_with_slot(conn)
    _run_session(conn, program_id, date(2026, 1, 1), sets=[12, 12, 12], rir=3)
    edit_slot(conn, slot_id, load=1000)

    assert _load_of_next_open(conn, program_id, date(2026, 1, 8)) == 1000  # 100 lb


# ---------------------------------------------------------------------------
# 6. Hand edit during an open Session, then that Session earned -> the edit wins.
# ---------------------------------------------------------------------------


def test_06_an_edit_made_while_a_session_is_open_wins_over_its_result(
    conn: sqlite3.Connection,
):
    """Mutant (b): drop the floor -> the earned Session counts -> gets 1450 or 1100."""
    program_id, _, slot_id = _program_with_slot(conn)
    session_id, ps = _open(conn, program_id, date(2026, 1, 1))  # frozen at 1350
    edit_slot(conn, slot_id, load=1000)  # hand edit while this Session is open
    for _ in range(3):
        log_set(conn, session_id, ps["id"], 12, ps["load"], source=Source.SCRIPT)
    set_rir(conn, session_id, ps["id"], 3)
    finish_session(conn, session_id, today=_TODAY)

    assert _load_of_next_open(conn, program_id, date(2026, 1, 8)) == 1000


# ---------------------------------------------------------------------------
# 7. Editing only `increment` does not re-seed: next still opens at the earned load.
# ---------------------------------------------------------------------------


def test_07_editing_only_increment_does_not_reseed(conn: sqlite3.Connection):
    """Mutant (c): re-seed on every edit including `increment` -> gets 1350.
    The edit sets increment to 50, the barbell default, so the earned jump is
    unchanged (145 lb) and the only thing that could move the answer is a re-seed."""
    program_id, _, slot_id = _program_with_slot(conn)
    _run_session(conn, program_id, date(2026, 1, 1), sets=[12, 12, 12], rir=3)
    edit_slot(conn, slot_id, increment=50)

    assert _load_of_next_open(conn, program_id, date(2026, 1, 8)) == 1450


# ---------------------------------------------------------------------------
# 8. A voided Session is ignored: the next opens from the Session before it.
# ---------------------------------------------------------------------------


def test_08_a_voided_session_is_ignored_by_the_next_prescription(conn: sqlite3.Connection):
    program_id, _, _ = _program_with_slot(conn)
    _run_session(conn, program_id, date(2026, 1, 1), sets=[12, 12, 12], rir=3)  # -> 1450
    second = _run_session(conn, program_id, date(2026, 1, 8), sets=[12, 12, 12], rir=3)  # -> 1550
    void_session(conn, second, today=_TODAY)

    assert _load_of_next_open(conn, program_id, date(2026, 1, 15)) == 1450


# ---------------------------------------------------------------------------
# 9. Bodyweight Slot: earning bumps rep_hi on the next opened Session.
# ---------------------------------------------------------------------------


def test_09_a_bodyweight_slot_earns_a_rep_bump_not_a_load_jump(conn: sqlite3.Connection):
    program_id, _, _ = _program_with_slot(conn, equipment="body only", load=0)
    _run_session(conn, program_id, date(2026, 1, 1), sets=[12, 12, 12], rir=3)

    _, ps = _open(conn, program_id, date(2026, 1, 8))
    assert ps["load"] == 0
    assert ps["rep_lo"] == 8
    assert ps["rep_hi"] == 14  # rep_hi + 2 increments (RIR 3)


# ---------------------------------------------------------------------------
# 10. needs_increment (machine, no override) -> next opens unchanged.
# ---------------------------------------------------------------------------


def test_10_needs_increment_never_moves_the_next_prescription(conn: sqlite3.Connection):
    program_id, _, _ = _program_with_slot(conn, equipment="machine", load=1000)
    _run_session(conn, program_id, date(2026, 1, 1), sets=[12, 12, 12], rir=3)

    _, ps = _open(conn, program_id, date(2026, 1, 8))
    assert ps["load"] == 1000
    assert ps["rep_lo"] == 8
    assert ps["rep_hi"] == 12


# ---------------------------------------------------------------------------
# 11. Preview route shows 145 lb after test 1's Session, matching what POST freezes.
# ---------------------------------------------------------------------------


def test_11_preview_route_shows_the_load_that_post_then_freezes(
    conn: sqlite3.Connection, client_factory
):
    """Mutant (a): raw Slot values in `open_session` and the preview -> gets 135
    from both, so the 145 assertions fail."""
    program_id, _, slot_id = _program_with_slot(conn)
    _run_session(conn, program_id, date(2026, 1, 1), sets=[12, 12, 12], rir=3)

    client = client_factory(today=date(2026, 1, 8))
    preview = client.get("/sessions/today", params={"program_id": program_id}).json()
    assert preview["status"] == "preview"
    [slot_json] = preview["slots"]
    assert slot_json["id"] == slot_id
    assert slot_json["load"] == 1450
    assert slot_json["rep_lo"] == 8
    assert slot_json["rep_hi"] == 12
    assert slot_json["target_sets"] == 3
    assert "seeded_after_session_id" not in slot_json

    opened = client.post("/sessions", json={"program_id": program_id}).json()["id"]
    assert session_detail(conn, opened)["exercises"][0]["prescribed_set"]["load"] == 1450


# ---------------------------------------------------------------------------
# 12. Block Review diff: after the chain, one entry 1350 -> 1550; applying writes 1550.
# ---------------------------------------------------------------------------


def test_12_block_review_diff_saves_where_you_are_back_to_the_template(
    conn: sqlite3.Connection,
):
    """The third Session (opened at 155) is held, so the fold reads "hold" and a
    fold-gated diff would propose nothing. The diff compares where the next
    Session opens (155) with the stored template (135), so it still proposes
    1350 -> 1550.

    Mutant (d): gate `build_program_diff` on `progress_for_slot` returning
    "hold" -> the one-entry assertion fails (gets zero)."""
    program_id, _, slot_id = _program_with_slot(conn)
    _run_session(conn, program_id, date(2026, 1, 1), sets=[12, 12, 12], rir=3)  # -> 1450
    _run_session(conn, program_id, date(2026, 1, 8), sets=[12, 12, 12], rir=3)  # -> 1550
    _run_session(conn, program_id, date(2026, 1, 15), sets=[5, 5, 5])  # held, opened at 1550

    diff = build_program_diff(conn, program_id)
    assert len(diff) == 1
    entry = diff[0]
    assert entry["slot_id"] == slot_id
    assert entry["status"] == "progress"
    assert entry["applicable"] is True
    assert entry["current"]["load"] == 1350
    assert entry["next"]["load"] == 1550
    assert entry["next"]["rep_lo"] == 8
    assert entry["next"]["rep_hi"] == 12
    assert "135 lb" in entry["summary"] and "155 lb" in entry["summary"]

    assert apply_program_diff(conn, diff) == 1
    assert get_slot_or_raise(conn, slot_id)["load"] == 1550
    assert build_program_diff(conn, program_id) == []  # saved: nothing left to propose
    assert _load_of_next_open(conn, program_id, date(2026, 1, 22)) == 1550


# ---------------------------------------------------------------------------
# 13. stall restarts after a hand edit: two holds, edit, one hold -> False.
# ---------------------------------------------------------------------------


def test_13_stall_restarts_after_a_hand_edit(conn: sqlite3.Connection):
    """Mutant (b): drop the floor -> the two holds before the edit still count
    as the last two outings, so `stall` is True and the assertion fails."""
    program_id, _, slot_id = _program_with_slot(conn)
    _run_session(conn, program_id, date(2026, 1, 1), sets=[5, 5, 5])
    _run_session(conn, program_id, date(2026, 1, 8), sets=[5, 5, 5])
    assert stall(conn, slot_id) is True

    edit_slot(conn, slot_id, load=1100)
    _run_session(conn, program_id, date(2026, 1, 15), sets=[5, 5, 5])
    assert stall(conn, slot_id) is False


# ---------------------------------------------------------------------------
# 14. Migration: an existing Slot reads seeded_after_session_id == 0.
# ---------------------------------------------------------------------------


def test_14_slot_predating_migration_0040_reads_seed_zero(tmp_path: Path):
    legacy_dir = tmp_path / "migrations_before_0040"
    legacy_dir.mkdir()
    for path in MIGRATIONS_DIR.glob("*.sql"):
        if path.name != "0040_slot_seed.sql":
            shutil.copy(path, legacy_dir / path.name)

    conn = connect(tmp_path / "legacy.db")
    try:
        run_migrations(conn, legacy_dir)
        exercise_id = _make_exercise(conn)
        program_id = create_program(conn, _area_id(conn), "Legacy", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Card A")
        conn.execute(
            "INSERT INTO slot (card_id, exercise_id, position, target_sets, rep_lo, rep_hi, load) "
            "VALUES (?, ?, 0, 3, 8, 12, 1350)",
            (card_id, exercise_id),
        )
        conn.commit()

        applied = run_migrations(conn)  # the full directory, which now includes 0040
        assert applied == ["0040_slot_seed.sql"]

        row = conn.execute("SELECT seeded_after_session_id FROM slot_live").fetchone()
        assert row["seeded_after_session_id"] == 0
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Supporting: the prescription module is a pure read.
# ---------------------------------------------------------------------------


def test_next_prescription_writes_nothing(conn: sqlite3.Connection):
    program_id, _, slot_id = _program_with_slot(conn)
    _run_session(conn, program_id, date(2026, 1, 1), sets=[12, 12, 12], rir=3)
    before = conn.total_changes

    slot = get_slot_or_raise(conn, slot_id)
    assert next_prescription(conn, slot)["load"] == 1450
    assert progress_for_slot(conn, slot_id)["next_load"] == 1450
    assert conn.total_changes == before
