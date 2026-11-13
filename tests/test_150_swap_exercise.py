"""Ticket 150: swap a Slot's exercise for good, from the Session you did it in.

`swap_exercise` edits the live Slot (new exercise, load 0, no increment) and
this Session's `prescribed_set` in one transaction, routes `on_correction`
only for a finished Session, and re-seeds the Slot just before this Session
so the sets added to it afterwards reach the next prescription (D3).
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.sources import Source
from core.training import slot_swap
from core.training.prescription import next_prescription
from core.training.programs import create_card, create_program
from core.training.progression import progress_for_slot
from core.training.session_backfill import backfill_set
from core.training.session_log import log_set, session_detail, void_set
from core.training.sessions import finish_session, open_session, void_session
from core.training.slot_swap import SwapConflict, swap_exercise
from core.training.slots import create_slot, edit_slot, get_slot_or_raise

_DAY_A = date(2026, 3, 2)
_DAY_B = date(2026, 3, 4)
_TODAY = date(2026, 3, 5)


def _exercise(conn: sqlite3.Connection, slug: str, equipment: str = "dumbbell") -> int:
    exercise_id = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
        "VALUES (?, ?, ?, 'beginner', '[]', '[]')",
        (slug, slug.replace("-", " ").title(), equipment),
    ).lastrowid
    conn.commit()
    return int(exercise_id)


@pytest.fixture
def gym(conn: sqlite3.Connection) -> dict:
    """Card A does Row (load 1000); Card B does Press (Slot load 1350,
    increment 50), then Curl. Card A's Session is finished with Row lifted at
    1000, so Card B is next in the ring."""
    area_id = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    ids = {name: _exercise(conn, name) for name in ("press", "incline-press", "row", "curl", "retired")}
    conn.execute("UPDATE exercise SET deleted_at = '2026-01-01T00:00:00Z' WHERE id = ?", (ids["retired"],))
    conn.commit()
    program_id = create_program(conn, area_id, "Full Body", today=_DAY_A)
    card_a = create_card(conn, program_id, "A")
    card_b = create_card(conn, program_id, "B")
    create_slot(conn, card_a, ids["row"], 2, 8, 10, 1000)
    press_slot = create_slot(conn, card_b, ids["press"], 2, 8, 10, 1350, increment=50)
    curl_slot = create_slot(conn, card_b, ids["curl"], 2, 12, 15, 250)
    a_session = open_session(conn, program_id, _DAY_A, source=Source.SCRIPT)
    a_ps = session_detail(conn, a_session)["exercises"][0]["prescribed_set"]["id"]
    for _ in range(2):
        log_set(conn, a_session, a_ps, 9, 1000, source=Source.SCRIPT)
    finish_session(conn, a_session, today=_DAY_A)
    return {
        "conn": conn, "program_id": program_id, "card_a": card_a, "card_b": card_b,
        "press_slot": press_slot, "curl_slot": curl_slot, **ids,
    }


def _open_b(gym: dict) -> tuple[int, int]:
    """Card B's Session, and its Press prescribed set."""
    conn = gym["conn"]
    session_id = open_session(conn, gym["program_id"], _DAY_B, source=Source.SCRIPT)
    ps_id = next(
        e["prescribed_set"]["id"] for e in session_detail(conn, session_id)["exercises"]
        if e["prescribed_set"]["exercise_id"] == gym["press"]
    )
    return session_id, ps_id


def _finished_b(gym: dict) -> tuple[int, int]:
    session_id, ps_id = _open_b(gym)
    finish_session(gym["conn"], session_id, today=_DAY_B)
    return session_id, ps_id


def _swap(gym: dict, session_id: int, ps_id: int, exercise_id: int) -> int:
    return swap_exercise(gym["conn"], session_id, ps_id, exercise_id, today=_TODAY)


def _snapshot(conn: sqlite3.Connection) -> tuple[list[tuple], list[tuple]]:
    return (
        [tuple(r) for r in conn.execute("SELECT * FROM slot ORDER BY id")],
        [tuple(r) for r in conn.execute("SELECT * FROM prescribed_set ORDER BY id")],
    )


class TestTheSwapWritesTheSlotAndThisSession:
    @pytest.mark.parametrize("finished", [False, True])
    def test_slot_and_prescribed_set_change_and_nothing_else(self, gym, finished):
        conn = gym["conn"]
        session_id, ps_id = (_finished_b if finished else _open_b)(gym)
        slots_before, sets_before = _snapshot(conn)

        assert _swap(gym, session_id, ps_id, gym["incline-press"]) == gym["press_slot"]

        slot = get_slot_or_raise(conn, gym["press_slot"])
        assert (slot["exercise_id"], slot["load"], slot["increment"]) == (gym["incline-press"], 0, None)
        assert (slot["target_sets"], slot["rep_lo"], slot["rep_hi"], slot["position"]) == (2, 8, 10, 0)
        assert slot["seeded_after_session_id"] == session_id - 1
        ps = conn.execute("SELECT * FROM prescribed_set WHERE id = ?", (ps_id,)).fetchone()
        assert (ps["exercise_id"], ps["load"]) == (gym["incline-press"], 0)

        slots_after, sets_after = _snapshot(conn)
        changed_slots = [a for a, b in zip(slots_after, slots_before, strict=True) if a != b]
        changed_sets = [a for a, b in zip(sets_after, sets_before, strict=True) if a != b]
        assert [r[0] for r in changed_slots] == [gym["press_slot"]]
        assert [r[0] for r in changed_sets] == [ps_id]
        old = dict(zip(ps.keys(), next(b for b in sets_before if b[0] == ps_id), strict=True))
        assert {k for k in ps.keys() if ps[k] != old[k]} == {"exercise_id", "load"}

    def test_a_voided_set_does_not_block_the_swap(self, gym):
        conn = gym["conn"]
        session_id, ps_id = _open_b(gym)
        logged = log_set(conn, session_id, ps_id, 9, 1350, source=Source.SCRIPT)
        void_set(conn, session_id, logged, today=_TODAY)
        _swap(gym, session_id, ps_id, gym["incline-press"])
        assert get_slot_or_raise(conn, gym["press_slot"])["exercise_id"] == gym["incline-press"]

    def test_the_two_writes_are_one_transaction(self, gym, monkeypatch: pytest.MonkeyPatch):
        conn = gym["conn"]
        session_id, ps_id = _finished_b(gym)
        before = _snapshot(conn)

        def failing_edit_slot(c, slot_id, **kwargs):
            c.execute("UPDATE slot SET load = 999 WHERE id = ?", (slot_id,))
            raise ValueError("refused inside edit_slot")

        monkeypatch.setattr(slot_swap, "edit_slot", failing_edit_slot)
        with pytest.raises(ValueError, match="inside edit_slot"):
            _swap(gym, session_id, ps_id, gym["incline-press"])
        assert _snapshot(conn) == before


class TestRefusals:
    def _refused(self, gym, session_id, ps_id, exercise_id, error, match):
        before = _snapshot(gym["conn"])
        with pytest.raises(error, match=match):
            _swap(gym, session_id, ps_id, exercise_id)
        assert _snapshot(gym["conn"]) == before

    @pytest.mark.parametrize("finished", [False, True])
    def test_a_prescribed_set_with_a_live_logged_set(self, gym, finished):
        session_id, ps_id = _open_b(gym)
        log_set(gym["conn"], session_id, ps_id, 9, 1350, source=Source.SCRIPT)
        if finished:
            finish_session(gym["conn"], session_id, today=_DAY_B)
        self._refused(gym, session_id, ps_id, gym["incline-press"], SwapConflict, "1 logged set")

    def test_a_backfilled_set_counts_as_lifted(self, gym):
        session_id, ps_id = _finished_b(gym)
        backfill_set(gym["conn"], session_id, ps_id, 9, 1350, source=Source.WEB, today=_TODAY)
        self._refused(gym, session_id, ps_id, gym["incline-press"], SwapConflict, "logged set")

    def test_a_soft_deleted_exercise(self, gym):
        session_id, ps_id = _open_b(gym)
        self._refused(gym, session_id, ps_id, gym["retired"], ValueError, "retired")

    def test_the_same_exercise(self, gym):
        session_id, ps_id = _open_b(gym)
        self._refused(gym, session_id, ps_id, gym["press"], ValueError, "already Press")

    def test_an_exercise_the_card_already_has(self, gym):
        session_id, ps_id = _open_b(gym)
        self._refused(gym, session_id, ps_id, gym["curl"], SwapConflict, "already has Curl")

    def test_another_cards_exercise_is_allowed(self, gym):
        session_id, ps_id = _open_b(gym)
        _swap(gym, session_id, ps_id, gym["row"])
        assert get_slot_or_raise(gym["conn"], gym["press_slot"])["exercise_id"] == gym["row"]

    def test_a_slot_changed_since_the_session_opened(self, gym):
        session_id, ps_id = _open_b(gym)
        edit_slot(gym["conn"], gym["press_slot"], exercise_id=gym["incline-press"])
        self._refused(gym, session_id, ps_id, gym["row"], SwapConflict, "0 live Slots")

    def test_an_unknown_exercise(self, gym):
        session_id, ps_id = _open_b(gym)
        self._refused(gym, session_id, ps_id, 99999, ValueError, "does not exist")

    @pytest.mark.parametrize("bad", [True, 1.0, "2", None])
    def test_a_non_int_exercise_id(self, gym, bad):
        session_id, ps_id = _open_b(gym)
        self._refused(gym, session_id, ps_id, bad, ValueError, "exercise_id must be an int")

    def test_a_voided_session(self, gym):
        session_id, ps_id = _finished_b(gym)
        void_session(gym["conn"], session_id, today=_TODAY)
        self._refused(gym, session_id, ps_id, gym["incline-press"], ValueError, "voided")

    def test_a_prescribed_set_of_another_session(self, gym):
        session_id, _ = _open_b(gym)
        a_ps = gym["conn"].execute(
            "SELECT id FROM prescribed_set WHERE session_id = ?", (session_id - 1,)
        ).fetchone()["id"]
        self._refused(gym, session_id, a_ps, gym["incline-press"], ValueError, "does not belong")


class TestRepairHook:
    def _spy(self, monkeypatch) -> list[tuple[date, date]]:
        calls: list[tuple[date, date]] = []
        monkeypatch.setattr(
            slot_swap, "on_correction", lambda c, today, repaired_on: calls.append((today, repaired_on))
        )
        return calls

    def test_a_finished_session_routes_on_correction(self, gym, monkeypatch: pytest.MonkeyPatch):
        calls = self._spy(monkeypatch)
        session_id, ps_id = _finished_b(gym)
        _swap(gym, session_id, ps_id, gym["incline-press"])
        assert calls == [(_TODAY, _DAY_B)]

    def test_an_open_session_does_not(self, gym, monkeypatch: pytest.MonkeyPatch):
        calls = self._spy(monkeypatch)
        session_id, ps_id = _open_b(gym)
        _swap(gym, session_id, ps_id, gym["incline-press"])
        assert calls == []

    def test_a_refusal_routes_nothing(self, gym, monkeypatch: pytest.MonkeyPatch):
        calls = self._spy(monkeypatch)
        session_id, ps_id = _finished_b(gym)
        with pytest.raises(ValueError):
            _swap(gym, session_id, ps_id, gym["press"])
        assert calls == []


class TestTheSwappedSessionStaysInTheSlotsHistory:
    """D3. Every Session here is the newest that exists, so a re-seed past
    MAX(session.id) would drop it and the Slot would open at its seed (0)."""

    def test_sets_backfilled_after_a_swap_open_the_next_session(self, gym):
        conn = gym["conn"]
        session_id, ps_id = _finished_b(gym)
        _swap(gym, session_id, ps_id, gym["incline-press"])
        for reps, load in ((13, 350), (10, 450)):
            backfill_set(conn, session_id, ps_id, reps, load, rir=1, source=Source.WEB, today=_TODAY)

        slot = get_slot_or_raise(conn, gym["press_slot"])
        assert progress_for_slot(conn, slot["id"])["status"] == "calibrating"
        assert next_prescription(conn, slot) == {"target_sets": 2, "rep_lo": 8, "rep_hi": 10, "load": 450}

    def test_sets_logged_after_a_swap_on_an_open_session_count_once_it_finishes(self, gym):
        conn = gym["conn"]
        session_id, ps_id = _open_b(gym)
        _swap(gym, session_id, ps_id, gym["incline-press"])
        for load in (400, 400):
            log_set(conn, session_id, ps_id, 9, load, source=Source.WEB)
        finish_session(conn, session_id, today=_DAY_B)

        slot = get_slot_or_raise(conn, gym["press_slot"])
        assert next_prescription(conn, slot)["load"] == 400

    def test_history_is_per_card(self, gym):
        """Card A's Row was lifted at 1000; Card B's swapped-in Row reads only
        Card B's Session (D4)."""
        conn = gym["conn"]
        session_id, ps_id = _finished_b(gym)
        _swap(gym, session_id, ps_id, gym["row"])
        backfill_set(conn, session_id, ps_id, 9, 600, source=Source.WEB, today=_TODAY)
        assert next_prescription(conn, get_slot_or_raise(conn, gym["press_slot"]))["load"] == 600

    @pytest.mark.parametrize("finished", [False, True])
    def test_the_swap_alone_opens_at_pick_your_weight(self, gym, finished):
        """With nothing lifted yet the next Session opens at 0, never the old
        exercise's 1350: a finished Session with no sets settles on its own
        prescribed load, so the swap zeroes that too."""
        conn = gym["conn"]
        session_id, ps_id = (_finished_b if finished else _open_b)(gym)
        _swap(gym, session_id, ps_id, gym["incline-press"])
        assert next_prescription(conn, get_slot_or_raise(conn, gym["press_slot"]))["load"] == 0
