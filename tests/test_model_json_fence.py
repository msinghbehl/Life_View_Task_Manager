"""A fenced JSON reply must still parse, and a core refusal must still speak.

⚠️ Both bugs here were found by simulating a real user for the first time,
and the first one made the bot **100% non-functional** while looking
perfectly healthy from the outside.

`response_format: {"type": "json_object"}` is an OpenAI-family parameter.
Anthropic models reached through OpenRouter ignore it and answer the way
they normally would -- wrapping the object in a ```json fence. The HTTP
call returns 200 with a good body, so nothing raised, no fallback model
was tried, and `json.loads` failed on the backticks. Every single message
became `Unclassified`. From the user's chair it looked like a bot that
could not understand plain English.

The stripping lives in `clients.openrouter.call_openrouter` -- the one point
model output enters the system -- rather than in the classifier's parser,
because it is a transport concern and because 03 D9 promises models swap
by env var alone. A parser tolerant of only one provider's habits would
quietly break that promise.
"""
from __future__ import annotations

import json

import pytest

from clients.openrouter import _strip_json_fence


class TestStripJsonFence:
    def test_strips_a_json_labelled_fence(self):
        assert _strip_json_fence('```json\n{"operations": []}\n```') == '{"operations": []}'

    def test_strips_a_bare_fence(self):
        assert _strip_json_fence('```\n{"a": 1}\n```') == '{"a": 1}'

    def test_leaves_clean_json_untouched(self):
        assert _strip_json_fence('{"operations": []}') == '{"operations": []}'

    def test_leaves_backticks_inside_a_string_value_alone(self):
        """Only an OUTER fence is stripped -- a value containing backticks
        is ordinary data and must survive intact."""
        raw = '{"note": "use ```code``` here"}'
        assert json.loads(_strip_json_fence(raw))["note"] == "use ```code``` here"

    @pytest.mark.parametrize(
        "raw",
        [
            '```json\n{"operations": []}\n```',
            '```JSON\n{"operations": []}\n```',
            '  ```json\n{"operations": []}\n```  ',
            '```json{"operations": []}```',
        ],
    )
    def test_every_shape_the_models_actually_emit_parses(self, raw: str):
        assert json.loads(_strip_json_fence(raw)) == {"operations": []}


class TestACoreRefusalReachesTheUser:
    """⚠️ Found in the same simulation: "$40 on dinner out" resolved
    against a COUNT Allowance and raised
    `Entry unit USD does not match allowance 5's unit COUNT` straight out
    of `execute_operations`.

    `bot.py`'s poller wraps `_dispatch_update` in `except Exception`,
    logs, and advances the offset -- so the raise was delivered as
    **complete silence**. The person sees no receipt, no error, nothing,
    and cannot tell it apart from success. A refusal from `core/` is
    written to be read; it has to reach them.
    """

    def test_a_unit_mismatch_becomes_a_question_not_an_exception(self, conn):
        from datetime import date

        from bot_ops.execute import execute_operations
        from bot_ops.operations import EntryOperation
        from core.allowances import AllowancePeriod, Direction, create_allowance
        from core.units import Unit

        area_id = conn.execute("SELECT id FROM area WHERE label='Fitness'").fetchone()["id"]
        counted = create_allowance(
            conn, area_id, "Eating out", Direction.CAP, AllowancePeriod.WEEK,
            Unit.COUNT, 2, date(2026, 9, 1),
        )

        result = execute_operations(
            conn,
            [EntryOperation(
                amount=4000, unit="USD", occurred_on="2026-09-07",
                allowance_ids=(counted,), candidate_names=("Eating out",),
            )],
            date(2026, 9, 7),
        )

        assert len(result.questions) == 1
        assert "does not match" in result.questions[0].text
        assert conn.execute("SELECT COUNT(*) AS n FROM entry").fetchone()["n"] == 0

    def test_one_bad_operation_does_not_discard_the_others(self, conn):
        """The catch is per-Operation, so a three-part message still lands
        the two parts that were fine."""
        from datetime import date

        from bot_ops.execute import execute_operations
        from bot_ops.operations import EntryOperation, ItemOperation
        from core.allowances import AllowancePeriod, Direction, create_allowance
        from core.units import Unit

        area_id = conn.execute("SELECT id FROM area WHERE label='Fitness'").fetchone()["id"]
        counted = create_allowance(
            conn, area_id, "Eating out", Direction.CAP, AllowancePeriod.WEEK,
            Unit.COUNT, 2, date(2026, 9, 1),
        )

        result = execute_operations(
            conn,
            [
                EntryOperation(
                    amount=4000, unit="USD", occurred_on="2026-09-07",
                    allowance_ids=(counted,), candidate_names=("Eating out",),
                ),
                ItemOperation(body="call the dentist", item_kind="Task", area_id=area_id),
            ],
            date(2026, 9, 7),
        )

        assert len(result.questions) == 1
        assert len(result.receipts) == 1
        assert "dentist" in result.receipts[0].text


class TestTheStripIsActuallyWiredIn:
    """⚠️ Testing `_strip_json_fence` alone proves nothing about the bug.

    The defect was never that the helper was wrong -- the helper did not
    exist. It was that raw model output reached `json.loads` untouched.
    A test that calls the helper directly still passes when the call site
    is deleted, which is precisely the "test that cannot fail" shape.
    So this drives `call_openrouter` itself with a stubbed transport.
    """

    class _FakeResponse:
        def __init__(self, content: str):
            self._content = content

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {"choices": [{"message": {"content": self._content}}]}

    class _FakeClient:
        def __init__(self, content: str):
            self._content = content

        def post(self, *_args, **_kwargs):
            return TestTheStripIsActuallyWiredIn._FakeResponse(self._content)

    def test_json_mode_returns_parseable_json_from_a_fenced_reply(self, monkeypatch):
        from clients.openrouter import call_openrouter

        monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
        monkeypatch.setenv("OPENROUTER_MODEL", "anthropic/claude-haiku-4.5")
        monkeypatch.setenv("OPENROUTER_FALLBACKS", "")

        raw = call_openrouter(
            "give me json",
            client=self._FakeClient('```json\n{"operations": []}\n```'),  # type: ignore[arg-type]
            json_mode=True,
        )

        assert json.loads(raw) == {"operations": []}

    def test_prose_mode_is_left_exactly_as_the_model_wrote_it(self, monkeypatch):
        """`notifier_ops.coaching` asks for prose with `json_mode=False`.
        Backticks there are the author's, not a transport artifact."""
        from clients.openrouter import call_openrouter

        monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
        monkeypatch.setenv("OPENROUTER_FALLBACKS", "")

        raw = call_openrouter(
            "write me a note",
            client=self._FakeClient("```keep these```"),  # type: ignore[arg-type]
            json_mode=False,
        )

        assert raw == "```keep these```"


class TestJsonFollowedByProse:
    """Found by the SECOND simulation, after ticket 41's prompt change.

    Inviting the model to recognise a non-event also invited it to explain
    itself: the reply became a good JSON object followed by a stray
    closing fence and a paragraph. `json.loads` fails on that exactly as
    it failed on a leading fence, and three messages in fifty became
    `Unclassified` -- including two that had previously asked a proper
    question."""

    def test_trailing_fence_and_explanation_are_discarded(self):
        raw = (
            '{\n  "operations": []\n}\n```\n\n'
            'The message "skincare" is too vague to classify. It does not '
            "clearly indicate:\n- A completion of a specific habit"
        )
        assert json.loads(_strip_json_fence(raw)) == {"operations": []}

    def test_a_leading_preamble_is_discarded(self):
        raw = 'Here is the classification:\n\n{"operations": [{"type": "item"}]}'
        assert json.loads(_strip_json_fence(raw)) == {"operations": [{"type": "item"}]}

    def test_a_brace_inside_a_string_does_not_truncate_the_object(self):
        """⚠️ Brace-counting must be string-aware. A note is free text and
        may contain a brace; naive counting would cut the object short and
        turn a good reply into an Unclassified row."""
        raw = '{"operations": [{"type": "item", "body": "burrito {sic} and }"}]} trailing junk'
        parsed = json.loads(_strip_json_fence(raw))
        assert parsed["operations"][0]["body"] == "burrito {sic} and }"

    def test_an_escaped_quote_does_not_end_the_string(self):
        raw = r'{"operations": [{"body": "he said \"hi\" }"}]}' + "\nnoise"
        parsed = json.loads(_strip_json_fence(raw))
        assert parsed["operations"][0]["body"] == 'he said "hi" }'

    def test_text_with_no_json_at_all_is_returned_unchanged(self):
        """A genuinely unparseable reply must still fail loudly enough to
        reach the retry, not be silently turned into something else."""
        assert _strip_json_fence("I cannot help with that.") == "I cannot help with that."
