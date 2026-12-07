"""An estimated food's numbers are validated before they are offered (67).

⚠️ The validation is arithmetic and physics, never a second model call:
it costs nothing, cannot itself hallucinate, and catches the failure that
matters — a confident wrong number written into a fold the user then
reads as fact.
"""
from __future__ import annotations

import json

from bot_ops.execute_food_lookup import _lookup_nutrition, _validation_error


class TestTheEnergyConstraint:
    def test_protein_cannot_carry_more_energy_than_the_food_has(self):
        """The load-bearing check. Protein is 4 kcal/g, so 50 g is 200
        calories of energy — it cannot live in a 100-calorie food. A
        model inventing one number rarely keeps the other consistent, so
        this single constraint rejects most invented pairs."""
        assert _validation_error("1 bar", 100, 50_000) is not None

    def test_a_real_shake_passes(self):
        """150 cal / 30 g is 120 calories of protein energy in a
        150-calorie drink — tight, but true of real protein shakes. The
        check must not reject the foods it exists to protect."""
        assert _validation_error("1 can", 150, 30_000) is None

    def test_label_rounding_is_tolerated(self):
        """Both numbers are rounded independently on a real label, so
        protein energy can land slightly over. Rejecting that would fail
        honest products."""
        assert _validation_error("1 scoop", 120, 31_000) is None

    def test_absurd_magnitudes_are_rejected(self):
        assert _validation_error("1 banana", 10_000, 1_000) is not None
        assert _validation_error("1 shake", 2_000, 500_000) is not None

    def test_a_missing_portion_is_rejected(self):
        """An unnamed quantity is the largest source of wrong nutrition —
        "chicken" means nothing without "100 g"."""
        assert _validation_error("", 200, 20_000) is not None

    def test_zero_calorie_foods_are_fine(self):
        assert _validation_error("1 cup", 0, 0) is None


class TestTheRetry:
    def test_a_rejected_answer_is_re_asked_with_the_reason(self):
        """⚠️ Re-asking the same question unchanged mostly re-earns the
        same answer. The complaint must reach the model."""
        prompts: list[str] = []

        def model(prompt: str) -> str:
            prompts.append(prompt)
            if len(prompts) == 1:
                return json.dumps({"portion": "1 bar", "calories": 100, "protein_mg": 50_000})
            return json.dumps({"portion": "1 bar", "calories": 210, "protein_mg": 50_000})

        result = _lookup_nutrition("mystery bar", "1", model)
        assert result == {"portion": "1 bar", "calories": 210, "protein_mg": 50_000}
        assert "rejected" in prompts[1], "the second attempt must say what was wrong"
        assert "previous answer" in prompts[1]

    def test_an_over_cautious_unknown_is_pushed_back_on_once(self):
        """⚠️ This test used to assert the opposite — that an `unknown`
        was never re-asked — and that was wrong in practice.

        "chicken rice dish" came back unknown on three spellings
        running, not because it is unrecognisable but because it has no
        label and no standard serving, which is true of most of what
        anyone actually eats. One push-back naming the way out
        (decompose it) rescues those."""
        prompts: list[str] = []

        def model(prompt: str) -> str:
            prompts.append(prompt)
            if len(prompts) == 1:
                return json.dumps({"unknown": True})
            return json.dumps({"portion": "half a plate", "calories": 820, "protein_mg": 28_000})

        result = _lookup_nutrition("chicken rice dish", "1", model)
        assert result is not None and result["calories"] == 820
        assert "Decompose" in prompts[1]

    def test_a_repeated_unknown_is_finally_accepted(self):
        """The honest case survives. Something that genuinely is not food
        says unknown again and becomes a Question — still the right
        answer for it, and better than a fabricated number."""
        def model(prompt: str) -> str:
            return json.dumps({"unknown": True})

        assert _lookup_nutrition("asdfgh", "1", model) is None

    def test_persistently_invalid_numbers_are_never_offered(self):
        """⚠️ The whole point. If it cannot produce a defensible pair, the
        capture becomes a Question — it must never fall back to writing
        the bad numbers anyway."""
        def model(prompt: str) -> str:
            return json.dumps({"portion": "x", "calories": 10, "protein_mg": 90_000})

        assert _lookup_nutrition("nonsense", "1", model) is None


class TestTheNutritionModelOverride:
    """⚠️ Scoped to nutrition only, on purpose.

    The classifier runs on every message and is the whole per-message
    cost; the lookup fires only for a food not yet in the table. Upgrading
    the rare, reasoning-heavy call is cheap, and the classifier's own bugs
    have been prompt bugs that a bigger model would not have fixed.
    """

    def test_it_falls_back_when_unset(self, monkeypatch):
        """An additive override must change nothing for a deployment that
        never sets it."""
        from clients.openrouter import make_food_model_caller

        monkeypatch.delenv("OPENROUTER_FOOD_MODEL", raising=False)
        sentinel = object()
        assert make_food_model_caller(object(), fallback=sentinel) is sentinel  # type: ignore[arg-type]

    def test_it_replaces_the_caller_when_set(self, monkeypatch):
        from clients.openrouter import make_food_model_caller

        monkeypatch.setenv("OPENROUTER_FOOD_MODEL", "anthropic/claude-sonnet-5")
        sentinel = object()
        assert make_food_model_caller(object(), fallback=sentinel) is not sentinel  # type: ignore[arg-type]

    def test_the_override_reaches_call_openrouter(self, monkeypatch):
        """⚠️ Proves the env var is actually consulted at the transport,
        not merely read. A helper that picks the name and never passes it
        on would satisfy the two tests above and change no behaviour."""
        import httpx

        from clients.openrouter import call_openrouter

        monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
        monkeypatch.setenv("OPENROUTER_MODEL", "base/model")
        monkeypatch.setenv("OPENROUTER_FOOD_MODEL", "strong/model")
        seen: list[str] = []

        class _Resp:
            status_code = 200

            def raise_for_status(self) -> None: ...

            def json(self) -> dict:
                return {"choices": [{"message": {"content": '{"ok": true}'}}]}

        class _Client:
            def post(self, url, headers=None, json=None, timeout=None):  # noqa: A002
                seen.append(json["model"])
                return _Resp()

        call_openrouter("x", client=_Client(), model_env_var="OPENROUTER_FOOD_MODEL")  # type: ignore[arg-type]
        call_openrouter("x", client=_Client())  # type: ignore[arg-type]
        assert seen == ["strong/model", "base/model"]
        del httpx
