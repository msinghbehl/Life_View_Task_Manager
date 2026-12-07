"""Ticket 152: swap an exercise you already logged, for good or just this session.

Logged sets hang off `prescribed_set`, so they move with the swap unchanged
(D3). `for_good` is required and must be a bool (D2): for good is ticket
150's write (the Slot and this Session's prescribed set); just this session
writes the prescribed set alone, so the Card still does the old exercise.
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.sources import Source
from core.training import slot_swap
from core.training.prescription import next_prescription
from core.training.programs import create_card, create_program
from core.training.session_backfill import backfill_set
from core.training.session_log import log_set, session_detail
from core.training.sessions import finish_session, open_session
from core.training.slot_swap import SwapConflict, swap_exercise
from core.training.slots import create_slot, get_slot_or_raise

_DAY_A = date(2026, 3, 2)
_DAY_B = date(2026, 3, 4)
_DAY_A2 = date(2026, 3, 6)
_DAY_B2 = date(2026, 3, 9)
_TODAY = date(2026, 3, 10)


def _exercise(conn: sqlite3.Connection, slug: str) -> int:
    exercise_id = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
        "VALUES (?, ?, 'dumbbell', 'beginner', '[]', '[]')",
        (slug, slug.replace("-", " ").title()),
    ).lastrowid
    conn.commit()
    return int(exercise_id)


@pytest.fixture
def gym(conn: sqlite3.Connection) -> dict:
    """Card A does Row; Card B does Press (load 1350, increment 50), then Curl.
    Card A's Session is finished, so Card B is next in the ring."""
    area_id = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    ids = {name: _exercise(conn, name) for name in ("press", "incline-press", "row", "curl")}
    program_id = create_program(conn, area_id, "Full Body", today=_DAY_A)
    card_a = create_card(conn, program_id, "A")
    card_b = create_card(conn, program_id, "B")
    create_slot(conn, card_a, ids["row"], 2, 8, 10, 1000)
    press_slot = create_slot(conn, card_b, ids["press"], 2, 8, 10, 1350, increment=50)
    create_slot(conn, card_b, ids["curl"], 2, 12, 15, 250)
    a_session = open_session(conn, program_id, _DAY_A, source=Source.SCRIPT)
    finish_session(conn, a_session, today=_DAY_A)
    return {"conn": conn, "program_id": program_id, "press_slot": press_slot, **ids}


def _ps_of(conn: sqlite3.Connection, session_id: int, exercise_id: int) -> int:
    return next(
        e["prescribed_set"]["id"] for e in session_detail(conn, session_id)["exercises"]
        if e["prescribed_set"]["exercise_id"] == exercise_id
    )


def _card_b(gym: dict, day: date, press_loads: tuple[int, ...], *, finished: bool) -> tuple[int, int]:
    """Card B's Session with Press lifted 9 reps at each of `press_loads`."""
    conn = gym["conn"]
    session_id = open_session(conn, gym["program_id"], day, source=Source.SCRIPT)
    ps_id = _ps_of(conn, session_id, gym["press"])
    for load in press_loads:
        log_set(conn, session_id, ps_id, 9, load, rir=1, source=Source.SCRIPT)
    if finished:
        finish_session(conn, session_id, today=day)
    return session_id, ps_id


def _swap(gym: dict, session_id: int, ps_id: int, exercise_id: int, *, for_good: object) -> int | None:
    return swap_exercise(gym["conn"], session_id, ps_id, exercise_id, for_good=for_good, today=_TODAY)


def _rows(conn: sqlite3.Connection, table: str) -> list[tuple]:
    return [tuple(r) for r in conn.execute(f"SELECT * FROM {table} ORDER BY id")]  # noqa: S608


def _snapshot(conn: sqlite3.Connection) -> dict[str, list[tuple]]:
    return {t: _rows(conn, t) for t in ("slot", "prescribed_set", "logged_set")}


class TestForGoodMovesTheLoggedSets:
    @pytest.mark.parametrize("finished", [False, True])
    def test_the_slot_and_prescribed_set_change_and_the_sets_keep_every_column(self, gym, finished):
        conn = gym["conn"]
        session_id, ps_id = _card_b(gym, _DAY_B, (400, 400), finished=finished)
        before = _snapshot(conn)

        assert _swap(gym, session_id, ps_id, gym["incline-press"], for_good=True) == gym["press_slot"]

        slot = get_slot_or_raise(conn, gym["press_slot"])
        assert (slot["exercise_id"], slot["load"], slot["increment"]) == (gym["incline-press"], 0, None)
        assert slot["seeded_after_session_id"] == session_id - 1
        ps = conn.execute("SELECT * FROM prescribed_set WHERE id = ?", (ps_id,)).fetchone()
        assert (ps["exercise_id"], ps["load"]) == (gym["incline-press"], 0)
        after = _snapshot(conn)
        assert after["logged_set"] == before["logged_set"]
        assert len(after["logged_set"]) == 2

    @pytest.mark.parametrize("finished", [False, True])
    def test_the_new_slots_next_prescription_reads_those_sets(self, gym, finished):
        conn = gym["conn"]
        session_id, ps_id = _card_b(gym, _DAY_B, (400, 400), finished=finished)
        _swap(gym, session_id, ps_id, gym["incline-press"], for_good=True)
        if not finished:
            finish_session(conn, session_id, today=_DAY_B)

        slot = get_slot_or_raise(conn, gym["press_slot"])
        assert slot["exercise_id"] == gym["incline-press"]
        assert next_prescription(conn, slot)["load"] == 400

    def test_a_backfilled_set_moves_too(self, gym):
        conn = gym["conn"]
        session_id, ps_id = _card_b(gym, _DAY_B, (), finished=True)
        backfill_set(conn, session_id, ps_id, 9, 450, rir=1, source=Source.WEB, today=_TODAY)
        _swap(gym, session_id, ps_id, gym["incline-press"], for_good=True)
        assert next_prescription(conn, get_slot_or_raise(conn, gym["press_slot"]))["load"] == 450


class TestJustThisSession:
    @pytest.mark.parametrize("finished", [False, True])
    def test_only_the_prescribed_set_changes(self, gym, finished):
        conn = gym["conn"]
        session_id, ps_id = _card_b(gym, _DAY_B, (400, 400), finished=finished)
        before = _snapshot(conn)

        assert _swap(gym, session_id, ps_id, gym["incline-press"], for_good=False) is None

        after = _snapshot(conn)
        assert after["slot"] == before["slot"]
        assert after["logged_set"] == before["logged_set"]
        changed = [a for a, b in zip(after["prescribed_set"], before["prescribed_set"], strict=True) if a != b]
        assert [r[0] for r in changed] == [ps_id]
        ps = conn.execute("SELECT * FROM prescribed_set WHERE id = ?", (ps_id,)).fetchone()
        assert (ps["exercise_id"], ps["load"]) == (gym["incline-press"], 0)

    def test_the_old_slots_next_prescription_reads_the_session_before(self, gym):
        """B1 lifted Press at 1350, B2 at 600. Swapping B2's Press away just
        this session leaves B1 as the Press Slot's latest Session."""
        conn = gym["conn"]
        _card_b(gym, _DAY_B, (1350, 1350), finished=True)
        from_b1 = next_prescription(conn, get_slot_or_raise(conn, gym["press_slot"]))
        finish_session(conn, open_session(conn, gym["program_id"], _DAY_A2, source=Source.SCRIPT), today=_DAY_A2)
        b2, b2_ps = _card_b(gym, _DAY_B2, (600, 600), finished=True)
        assert next_prescription(conn, get_slot_or_raise(conn, gym["press_slot"]))["load"] == 600

        _swap(gym, b2, b2_ps, gym["incline-press"], for_good=False)

        slot = get_slot_or_raise(conn, gym["press_slot"])
        assert slot["exercise_id"] == gym["press"]
        assert next_prescription(conn, slot) == from_b1
        assert from_b1["load"] == 1350


class TestRefusals:
    def _refused(self, gym, session_id, ps_id, exercise_id, for_good, error, match):
        before = _snapshot(gym["conn"])
        with pytest.raises(error, match=match):
            _swap(gym, session_id, ps_id, exercise_id, for_good=for_good)
        assert _snapshot(gym["conn"]) == before

    def test_for_good_when_the_card_already_has_it(self, gym):
        session_id, ps_id = _card_b(gym, _DAY_B, (400,), finished=True)
        self._refused(gym, session_id, ps_id, gym["curl"], True, SwapConflict, "Card already has Curl")

    def test_just_this_session_when_the_session_already_has_it(self, gym):
        session_id, ps_id = _card_b(gym, _DAY_B, (400,), finished=True)
        self._refused(gym, session_id, ps_id, gym["curl"], False, SwapConflict, "session already has Curl")

    def test_for_good_when_only_the_session_has_it(self, gym):
        """A just-this-session swap put Row in this Session; the Card has no
        Row, but swapping Curl to Row for good would still give the Session
        two Row blocks."""
        conn = gym["conn"]
        session_id, ps_id = _card_b(gym, _DAY_B, (400,), finished=False)
        _swap(gym, session_id, ps_id, gym["row"], for_good=False)
        curl_ps = _ps_of(conn, session_id, gym["curl"])
        self._refused(gym, session_id, curl_ps, gym["row"], True, SwapConflict, "session already has Row")

    @pytest.mark.parametrize("bad", [None, 1, 0, "true", "false"])
    def test_for_good_must_be_a_bool(self, gym, bad):
        session_id, ps_id = _card_b(gym, _DAY_B, (400,), finished=True)
        self._refused(gym, session_id, ps_id, gym["incline-press"], bad, ValueError, "for_good must be true or false")


class TestRepairHook:
    def _spy(self, monkeypatch) -> list[tuple[date, date]]:
        calls: list[tuple[date, date]] = []
        monkeypatch.setattr(
            slot_swap, "on_correction", lambda c, today, repaired_on: calls.append((today, repaired_on))
        )
        return calls

    @pytest.mark.parametrize("for_good", [True, False])
    def test_a_finished_session_routes_on_correction(self, gym, monkeypatch, for_good):
        calls = self._spy(monkeypatch)
        session_id, ps_id = _card_b(gym, _DAY_B, (400,), finished=True)
        _swap(gym, session_id, ps_id, gym["incline-press"], for_good=for_good)
        assert calls == [(_TODAY, _DAY_B)]

    @pytest.mark.parametrize("for_good", [True, False])
    def test_an_open_session_does_not(self, gym, monkeypatch, for_good):
        calls = self._spy(monkeypatch)
        session_id, ps_id = _card_b(gym, _DAY_B, (400,), finished=False)
        _swap(gym, session_id, ps_id, gym["incline-press"], for_good=for_good)
        assert calls == []
