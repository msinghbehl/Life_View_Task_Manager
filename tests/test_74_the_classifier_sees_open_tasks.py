"""The classifier can see your open Tasks (ticket 74).

> *"when I tried to say run the dishwasher again it created a new task
> rather than marking the open one as complete"*

Five decisions, each tested here through the real bot path wherever one
exists:

- D1 every open Task enters the context, uncapped;
- D2/D3 a name completes a Task only on exactly one candidate, behind ✅,
  and the model's nominations are re-checked by code;
- D4 a capture that repeats an open Task lands immediately, with a
  stateless "That was #7" button;
- D5 ids are rendered the way they are typed, and a bare verb + id never
  reaches the model.
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import date
from typing import Any

import pytest

from bot_ops.classifier import classify_message
from bot_ops.classifier_parse import parse_response
from bot_ops.classifier_prompt import build_prompt, load_context
from bot_ops.execute import execute_operations
from bot_ops.ids import EntityRef, EntityTable
from bot_ops.operations import ActionOperation, ActionVerb, TaskChoiceOperation
from bot_transport import messages, state
from bot_transport.callbacks import handle_callback_query
from core.allowance_log import AllowancePeriod, Direction
from core.allowances import create_allowance
from core.habit_log import ScheduleKind
from core.habits import create_habit
from core.items import Kind, complete_task, create_item, delete_item, get_item_or_raise
from core.sources import Source
from core.units import Unit

TODAY = date(2026, 11, 6)


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Personal'").fetchone()["id"]


def _task(conn: sqlite3.Connection, body: str, due: str | None = None, kind: Kind = Kind.TASK) -> int:
    return create_item(conn, kind, body, _area(conn), due, source=Source.SCRIPT, today=TODAY)


class _NoModel:
    """A model that must not be called."""

    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, prompt: str) -> str:
        self.calls += 1
        raise AssertionError("the model was called for an exact id reference")


class _Model:
    def __init__(self, *ops: dict[str, Any]) -> None:
        self.ops = list(ops)
        self.prompts: list[str] = []

    def __call__(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return json.dumps({"operations": self.ops})


class _Telegram:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []
        self.answered: list[str] = []

    def send_message(self, chat_id, text, reply_markup=None, *, disable_notification=False):
        self.sent.append({"text": text, "reply_markup": reply_markup})

    def answer_callback_query(self, callback_id, text=None):
        self.answered.append(text or "")


def _say(conn: sqlite3.Connection, text: str, model: Any) -> _Telegram:
    telegram = _Telegram()
    messages.handle_message(conn, telegram, {"chat": {"id": 1}, "text": text, "message_id": 1}, model)
    return telegram


def _tap(conn: sqlite3.Connection, data: str) -> _Telegram:
    telegram = _Telegram()
    handle_callback_query(conn, telegram, {"id": "cb", "data": data, "message": {"chat": {"id": 1}}}, TODAY)
    return telegram


def _buttons(sent: dict[str, Any]) -> list[tuple[str, str]]:
    markup = sent["reply_markup"] or {"inline_keyboard": []}
    return [(b["text"], b["callback_data"]) for row in markup["inline_keyboard"] for b in row]


def _status(conn: sqlite3.Connection, item_id: int) -> str:
    return get_item_or_raise(conn, item_id)["status"]


# ---------------------------------------------------------------------------
# D1 -- the context
# ---------------------------------------------------------------------------


class TestOpenTasksEnterTheContext:
    def test_every_open_task_and_nothing_else(self, conn):
        open_id = _task(conn, "run the dishwasher", "2026-11-06")
        dateless = _task(conn, "fix the bike")
        done = _task(conn, "old chore")
        complete_task(conn, done, completed_on=TODAY)
        idea = _task(conn, "a podcast idea", kind=Kind.IDEA)
        gone = _task(conn, "deleted chore")
        delete_item(conn, gone)

        ids = [t["id"] for t in load_context(conn).open_tasks]
        assert ids == [open_id, dateless]
        assert idea not in ids

    def test_it_is_uncapped(self, conn):
        made = [_task(conn, f"chore {i}") for i in range(250)]
        assert [t["id"] for t in load_context(conn).open_tasks] == made

    def test_the_prompt_lists_them_with_their_due_date(self, conn):
        tid = _task(conn, "run the dishwasher", "2026-11-06")
        bare = _task(conn, "fix the bike")
        prompt = build_prompt(load_context(conn), "x", TODAY)
        assert f"- {tid}: run the dishwasher (due 2026-11-06)" in prompt
        assert f"- {bare}: fix the bike\n" in prompt


# ---------------------------------------------------------------------------
# D5 -- ids rendered as typed, and the exact-id fast path
# ---------------------------------------------------------------------------


class TestIdsAreRenderedAsTyped:
    def test_no_bare_number_names_anything_but_an_item(self, conn):
        hid = create_habit(conn, _area(conn), "Stretch", ScheduleKind.N_PER_WEEK, TODAY, n_per_week=3)
        aid = create_allowance(
            conn, _area(conn), "Snacks", Direction.CAP, AllowancePeriod.DAY, Unit.COUNT, 2, TODAY,
        )
        prompt = build_prompt(load_context(conn), "x", TODAY)
        assert f"- H{hid}: Stretch" in prompt
        assert f"- A{aid}: Snacks" in prompt
        assert not re.search(r"^- id=\d+: (Stretch|Snacks)", prompt, re.M)

    def test_a_prefixed_id_in_a_numeric_field_is_accepted(self, conn):
        hid = create_habit(conn, _area(conn), "Stretch", ScheduleKind.N_PER_WEEK, TODAY, n_per_week=3)
        raw = json.dumps({"operations": [{
            "type": "completion", "habit_id": f"H{hid}", "habit_name": "Stretch",
            "completed_on": TODAY.isoformat(),
        }]})
        (op,) = parse_response(load_context(conn), raw)
        assert op.habit_id == hid

    def test_the_wrong_prefix_in_a_numeric_field_is_refused(self, conn):
        hid = create_habit(conn, _area(conn), "Stretch", ScheduleKind.N_PER_WEEK, TODAY, n_per_week=3)
        raw = json.dumps({"operations": [{
            "type": "completion", "habit_id": f"A{hid}", "habit_name": "Stretch",
            "completed_on": TODAY.isoformat(),
        }]})
        with pytest.raises(ValueError):
            parse_response(load_context(conn), raw)


class TestAnExactIdSkipsTheModel:
    @pytest.mark.parametrize(
        ("text", "verb", "table", "argument"),
        [
            ("done 7", ActionVerb.DONE, EntityTable.ITEM, None),
            ("Done #7", ActionVerb.DONE, EntityTable.ITEM, None),
            ("done H3", ActionVerb.DONE, EntityTable.HABIT, None),
            ("void e19", ActionVerb.VOID, EntityTable.ENTRY, None),
            ("pause A5 2026-11-07", ActionVerb.PAUSE, EntityTable.ALLOWANCE, "2026-11-07"),
        ],
    )
    def test_it_is_parsed_in_code(self, conn, text, verb, table, argument):
        model = _NoModel()
        result = classify_message(conn, text, TODAY, model)
        assert result is not None and model.calls == 0
        (op,) = result.operations
        assert isinstance(op, ActionOperation)
        assert (op.verb, op.ref.table, op.argument) == (verb, table, argument)

    @pytest.mark.parametrize("text", ["pause A5 friday", "done the dishwasher", "extend G2 2026-12-01"])
    def test_anything_more_goes_to_the_model(self, conn, text):
        model = _Model()
        classify_message(conn, text, TODAY, model)
        assert len(model.prompts) == 1

    def test_done_7_reaches_task_7_through_the_real_bot_path(self, conn):
        """⚠️ The wiring, not the parser: `handle_message` is what `bot.py`
        calls, and a spy that is never invoked proves the model was skipped."""
        for i in range(6):
            _task(conn, f"filler {i}")
        tid = _task(conn, "run the dishwasher", "2026-11-06")
        assert tid == 7
        create_habit(conn, _area(conn), "Habit seven", ScheduleKind.N_PER_WEEK, TODAY, n_per_week=1)
        model = _NoModel()
        telegram = _say(conn, "done 7", model)
        assert model.calls == 0
        assert telegram.sent[-1]["text"] == 'Done Task #7 "run the dishwasher" (due 2026-11-06)?'


# ---------------------------------------------------------------------------
# D2/D3 -- completion by name: the model nominates, code decides
# ---------------------------------------------------------------------------


def _task_done(*candidates: Any) -> dict[str, Any]:
    return {"type": "task_done", "said": "the dishwasher", "candidates": list(candidates)}


class TestTheModelNominatesCodeDecides:
    def test_one_valid_candidate_is_a_confirmation_quoting_the_stored_task(self, conn):
        tid = _task(conn, "run the dishwasher", "2026-11-06")
        telegram = _say(conn, "ran the dishwasher", _Model(_task_done(tid)))
        (sent,) = telegram.sent
        assert sent["text"] == f'Done Task #{tid} "run the dishwasher" (due 2026-11-06)?'
        assert [d.split(":")[0] for _, d in _buttons(sent)] == ["confirm", "decline"]
        assert _status(conn, tid) == "Open"

    def test_invalid_nominations_are_dropped_before_counting(self, conn):
        tid = _task(conn, "run the dishwasher")
        done = _task(conn, "run the dishwasher last week")
        complete_task(conn, done, completed_on=TODAY)
        note = _task(conn, "dishwasher manual", kind=Kind.NOTE)
        (op,) = parse_response(
            load_context(conn), json.dumps({"operations": [_task_done(tid, done, note, 999, "junk")]})
        )
        assert op == ActionOperation(ActionVerb.DONE, EntityRef(EntityTable.ITEM, tid))

    def test_two_valid_candidates_ask_and_never_complete(self, conn):
        a = _task(conn, "run the dishwasher", "2026-11-06")
        b = _task(conn, "empty the dishwasher")
        telegram = _say(conn, "did the dishwasher", _Model(_task_done(a, b)))
        (sent,) = telegram.sent
        assert "Which" in sent["text"]
        assert _buttons(sent) == [
            (f'#{a} "run the dishwasher" (due 2026-11-06)', f"taskdone:{a}"),
            (f'#{b} "empty the dishwasher"', f"taskdone:{b}"),
        ]
        assert (_status(conn, a), _status(conn, b)) == ("Open", "Open")

    def test_tapping_a_choice_completes_exactly_that_task(self, conn):
        a = _task(conn, "run the dishwasher")
        b = _task(conn, "empty the dishwasher")
        telegram = _tap(conn, f"taskdone:{b}")
        assert (_status(conn, a), _status(conn, b)) == ("Open", "Done")
        assert telegram.sent[-1]["text"] == f'✅ Done: #{b} "empty the dishwasher"'

    def test_a_choice_tapped_after_the_task_closed_writes_nothing_and_says_so(self, conn):
        a = _task(conn, "run the dishwasher")
        complete_task(conn, a, completed_on=TODAY)
        telegram = _tap(conn, f"taskdone:{a}")
        assert telegram.sent[-1]["text"].startswith("⚠️")

    def test_no_valid_candidate_falls_back_to_ordinary_handling(self, conn):
        """Nothing else emitted -> ticket 41's held-and-/retry reply."""
        telegram = _say(conn, "did the dishwasher", _Model(_task_done(999)))
        assert "/retry" in telegram.sent[-1]["text"]

    def test_a_choice_of_two_is_its_own_operation(self, conn):
        a, b = _task(conn, "one"), _task(conn, "two")
        (op,) = parse_response(load_context(conn), json.dumps({"operations": [_task_done(a, b)]}))
        assert op == TaskChoiceOperation(said="the dishwasher", candidates=(a, b))


# ---------------------------------------------------------------------------
# D4 -- a repeat is captured at once, with a stateless one-tap fix
# ---------------------------------------------------------------------------


def _item(body: str, repeat_of: list[Any], kind: str = "Task") -> dict[str, Any]:
    return {"type": "item", "item_kind": kind, "body": body, "area_id": None,
            "due_date": None, "repeat_of": repeat_of}


def _new_item_id(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT max(id) FROM item").fetchone()[0]


class TestARepeatIsCapturedAtOnce:
    def test_it_lands_immediately_and_offers_that_was_7(self, conn):
        tid = _task(conn, "run the dishwasher")
        telegram = _say(conn, "run the dishwasher", _Model(_item("run the dishwasher", [tid])))
        new = _new_item_id(conn)
        assert new != tid and _status(conn, new) == "Open"
        (sent,) = telegram.sent
        assert f"#{tid} is still open" in sent["text"]
        assert _buttons(sent) == [(f"That was #{tid}: mark it done", f"dup:{new}:{tid}")]

    @pytest.mark.parametrize("kind", ["Note", "Idea"])
    def test_only_a_task_is_offered_the_fix(self, conn, kind):
        tid = _task(conn, "run the dishwasher")
        telegram = _say(conn, "x", _Model(_item("run the dishwasher", [tid], kind)))
        assert _buttons(telegram.sent[0]) == []

    def test_two_candidates_get_no_button(self, conn):
        a, b = _task(conn, "run the dishwasher"), _task(conn, "run dishwasher again")
        telegram = _say(conn, "x", _Model(_item("run the dishwasher", [a, b])))
        assert _buttons(telegram.sent[0]) == []

    def test_a_repeat_of_a_closed_task_gets_no_button(self, conn):
        tid = _task(conn, "run the dishwasher")
        complete_task(conn, tid, completed_on=TODAY)
        telegram = _say(conn, "x", _Model(_item("run the dishwasher", [tid])))
        assert _buttons(telegram.sent[0]) == []

    def test_the_tap_completes_the_open_task_and_removes_the_repeat(self, conn):
        tid = _task(conn, "run the dishwasher")
        _say(conn, "x", _Model(_item("run the dishwasher", [tid])))
        new = _new_item_id(conn)
        state.PENDING.clear()  # a restart: the button must not need memory
        telegram = _tap(conn, f"dup:{new}:{tid}")
        assert _status(conn, tid) == "Done"
        assert _status(conn, new) == "Deleted"
        assert f"#{tid}" in telegram.sent[-1]["text"] and f"#{new}" in telegram.sent[-1]["text"]

    def test_a_tap_after_the_task_was_closed_elsewhere_writes_nothing(self, conn):
        tid = _task(conn, "run the dishwasher")
        _say(conn, "x", _Model(_item("run the dishwasher", [tid])))
        new = _new_item_id(conn)
        complete_task(conn, tid, completed_on=TODAY)
        telegram = _tap(conn, f"dup:{new}:{tid}")
        assert _status(conn, new) == "Open"
        assert telegram.sent[-1]["text"].startswith("⚠️")

    def test_a_tap_after_the_repeat_was_already_handled_writes_nothing(self, conn):
        tid = _task(conn, "run the dishwasher")
        _say(conn, "x", _Model(_item("run the dishwasher", [tid])))
        new = _new_item_id(conn)
        complete_task(conn, new, completed_on=TODAY)
        telegram = _tap(conn, f"dup:{new}:{tid}")
        assert _status(conn, tid) == "Open"
        assert telegram.sent[-1]["text"].startswith("⚠️")

    def test_a_malformed_button_says_so(self, conn):
        telegram = _tap(conn, "dup:abc")
        assert telegram.answered and not any(s["text"].startswith("✅") for s in telegram.sent)


class TestTheChoiceQuestionCarriesItsButtons:
    def test_execute_hands_back_the_buttons(self, conn):
        a, b = _task(conn, "one"), _task(conn, "two")
        result = execute_operations(conn, [TaskChoiceOperation("x", (a, b))], TODAY)
        (question,) = result.questions
        assert [d for _, d in question.buttons] == [f"taskdone:{a}", f"taskdone:{b}"]
