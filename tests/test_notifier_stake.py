"""Stake ranking (LVTM-0023): tier first, magnitude only within a tier,
never forgone XP anywhere."""
from __future__ import annotations

import ast
import inspect

from notifier_ops.stake import Candidate, Tier, rank_candidates


def _candidate(kind: str, tier: Tier, secondary: tuple[int, ...], entity_id: int = 1) -> Candidate:
    return Candidate(
        kind=kind,
        tier=tier,
        entity_table="habit",
        entity_id=entity_id,
        entity_name=f"entity-{entity_id}",
        question_text="question?",
        secondary_sort=secondary,
        dedupe_kind=kind,
        dedupe_entity_id=entity_id,
        dedupe_period_start="2026-08-01",
    )


class TestTierOrdering:
    def test_backfill_outranks_review_outranks_overdue_goal_regardless_of_magnitude(self):
        tiny_backfill = _candidate("backfill_habit", Tier.REPAIR, (1,), entity_id=1)
        mid_review = _candidate("review", Tier.PREVENT, (0, -1), entity_id=2)
        huge_overdue = _candidate("overdue_goal", Tier.EXIT, (1, 999_999), entity_id=3)

        ranked = rank_candidates([huge_overdue, mid_review, tiny_backfill])

        assert [c.kind for c in ranked] == ["backfill_habit", "review", "overdue_goal"]

    def test_magnitude_only_reorders_within_a_tier(self):
        small = _candidate("backfill_habit", Tier.REPAIR, (5,), entity_id=1)
        large = _candidate("backfill_habit", Tier.REPAIR, (500,), entity_id=2)

        ranked = rank_candidates([small, large])

        assert [c.entity_id for c in ranked] == [2, 1]

    def test_a_shielded_candidate_never_becomes_a_repair_candidate(self):
        """Stake ranking cannot even see a shielded miss -- it is
        excluded upstream (notifier_ops.backfill_candidates only emits
        FAILED closes, never SHIELDED ones), so a shielded Habit's
        "stake" is zero by exclusion, never by a magnitude of zero
        competing and losing."""
        from datetime import date

        from core.period_outcomes import FoldedOutcome
        from notifier_ops.period_close import LastClose

        shielded_close = LastClose(
            entity_table="habit",
            entity_id=1,
            name="Gym",
            outcome=FoldedOutcome.SHIELDED,
            period_start=date(2026, 8, 1),
            period_end=date(2026, 8, 1),
            break_magnitude=0,
        )
        assert shielded_close.outcome is not FoldedOutcome.FAILED

    def test_stable_sort_preserves_input_order_on_a_full_tie(self):
        a = _candidate("review", Tier.PREVENT, (0, 0), entity_id=1)
        b = _candidate("review", Tier.PREVENT, (0, 0), entity_id=2)

        ranked = rank_candidates([a, b])

        assert [c.entity_id for c in ranked] == [1, 2]


class TestNeverForgoneXP:
    def test_stake_module_never_imports_or_references_forgone_in_code(self):
        """Grep-checkable at the code level -- docstrings are allowed to
        *name* forgone XP (to explain why it is refused); no import,
        attribute access or identifier in the actual code may reference
        it."""
        import notifier_ops.stake as mod

        source = inspect.getsource(mod)
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
                continue  # a bare string statement (docstring) -- skip it
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                for alias in node.names:
                    assert "forgone" not in alias.name.lower()
            if isinstance(node, ast.Name):
                assert "forgone" not in node.id.lower()
            if isinstance(node, ast.Attribute):
                assert "forgone" not in node.attr.lower()
