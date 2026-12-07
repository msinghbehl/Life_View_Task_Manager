"""Version resolution, Supersede boundary arithmetic, the day-weighted
blend, and the shared pause-overlap test (LVTM-0024)."""
from __future__ import annotations

from datetime import date
from fractions import Fraction

import pytest

from core.periods import Period
from core.versions import (
    any_pause_covers,
    blend,
    blended_value_for_period,
    next_day_boundary,
    next_period_boundary,
    period_overlaps_pause,
    resolve_as_of,
    segments_for_period,
)

# ---------------------------------------------------------------------------
# resolve_as_of
# ---------------------------------------------------------------------------


class TestResolveAsOf:
    def test_returns_the_only_version_when_there_is_one(self):
        rows = [{"effective_from": "2026-01-01", "amount": 2400}]
        assert resolve_as_of(rows, date(2026, 6, 1))["amount"] == 2400

    def test_returns_the_latest_version_not_exceeding_as_of(self):
        rows = [
            {"effective_from": "2026-01-01", "amount": 2400},
            {"effective_from": "2026-03-15", "amount": 2100},
        ]
        assert resolve_as_of(rows, date(2026, 2, 1))["amount"] == 2400
        assert resolve_as_of(rows, date(2026, 3, 14))["amount"] == 2400
        assert resolve_as_of(rows, date(2026, 3, 15))["amount"] == 2100
        assert resolve_as_of(rows, date(2026, 12, 31))["amount"] == 2100

    def test_never_resolves_as_of_now_only_as_of_the_supplied_date(self):
        """A future-dated version (already queued by a Supersede) must
        not leak into a resolution for an earlier date."""
        rows = [
            {"effective_from": "2026-01-01", "amount": 2400},
            {"effective_from": "2099-01-01", "amount": 1},
        ]
        assert resolve_as_of(rows, date(2026, 6, 1))["amount"] == 2400

    def test_raises_when_no_version_applies_yet(self):
        rows = [{"effective_from": "2026-06-01", "amount": 2400}]
        with pytest.raises(ValueError):
            resolve_as_of(rows, date(2026, 1, 1))

    def test_works_with_date_objects_not_only_iso_strings(self):
        rows = [{"effective_from": date(2026, 1, 1), "amount": 2400}]
        assert resolve_as_of(rows, date(2026, 6, 1))["amount"] == 2400

    def test_custom_effective_from_key(self):
        rows = [{"starts": "2026-01-01", "n": 3}]
        assert resolve_as_of(rows, date(2026, 6, 1), effective_from_key="starts")["n"] == 3

    def test_rejects_a_non_date_effective_from_value(self):
        rows = [{"effective_from": 12345, "amount": 2400}]
        with pytest.raises(TypeError):
            resolve_as_of(rows, date(2026, 6, 1))


# ---------------------------------------------------------------------------
# Supersede boundaries — never today.
# ---------------------------------------------------------------------------


class TestSupersedeBoundaries:
    def test_next_day_boundary_is_the_day_after_today_never_today(self):
        today = date(2026, 8, 30)
        assert next_day_boundary(today) == date(2026, 8, 31)

    def test_next_period_boundary_is_the_day_after_the_current_period_ends(self):
        period = Period(start=date(2026, 8, 24), end=date(2026, 8, 30))
        assert next_period_boundary(period) == date(2026, 8, 31)


# ---------------------------------------------------------------------------
# The day-weighted blend — matches the ticket's worked arithmetic exactly.
# ---------------------------------------------------------------------------


class TestBlend:
    def test_matches_the_tickets_worked_example_exactly(self):
        # 2400 x (14/30) + 2100 x (16/30) = 2240
        result = blend([(2400, 14), (2100, 16)])
        assert result == Fraction(2240)

    def test_a_single_segment_returns_its_own_value(self):
        assert blend([(2400, 30)]) == Fraction(2400)

    def test_three_segments_blend_correctly(self):
        # (100*1 + 200*2 + 300*3) / 6 = (100+400+900)/6 = 1400/6
        result = blend([(100, 1), (200, 2), (300, 3)])
        assert result == Fraction(1400, 6)

    def test_rejects_zero_total_days(self):
        with pytest.raises(ValueError):
            blend([])

    def test_never_returns_a_float(self):
        result = blend([(100, 1), (200, 2)])
        assert isinstance(result, Fraction)
        assert not isinstance(result, float)


class TestSegmentsForPeriod:
    def test_period_entirely_before_any_change_is_one_segment(self):
        period = Period(start=date(2026, 8, 1), end=date(2026, 8, 31))
        versions = [(date(2026, 1, 1), 2400)]
        segments = segments_for_period(versions, period)
        assert segments == [(2400, 31)]

    def test_period_spanning_one_change_on_the_14th_matches_worked_example(self):
        # A 30-day month, changed on day 15 (effective the 15th) means 14
        # days old, 16 days new -- the ticket's own worked numbers.
        period = Period(start=date(2026, 9, 1), end=date(2026, 9, 30))
        versions = [
            (date(2026, 1, 1), 2400),
            (date(2026, 9, 15), 2100),
        ]
        segments = segments_for_period(versions, period)
        assert segments == [(2400, 14), (2100, 16)]
        assert blend(segments) == Fraction(2240)

    def test_blended_value_for_period_is_one_call_equivalent(self):
        period = Period(start=date(2026, 9, 1), end=date(2026, 9, 30))
        versions = [(date(2026, 1, 1), 2400), (date(2026, 9, 15), 2100)]
        assert blended_value_for_period(versions, period) == Fraction(2240)

    def test_a_period_spanning_two_changes_yields_three_segments(self):
        period = Period(start=date(2026, 9, 1), end=date(2026, 9, 30))
        versions = [
            (date(2026, 1, 1), 100),
            (date(2026, 9, 11), 200),
            (date(2026, 9, 21), 300),
        ]
        segments = segments_for_period(versions, period)
        assert segments == [(100, 10), (200, 10), (300, 10)]

    def test_unsorted_input_versions_still_resolve_correctly(self):
        period = Period(start=date(2026, 9, 1), end=date(2026, 9, 30))
        versions = [(date(2026, 9, 15), 2100), (date(2026, 1, 1), 2400)]
        segments = segments_for_period(versions, period)
        assert segments == [(2400, 14), (2100, 16)]

    def test_rejects_no_versions_at_all(self):
        period = Period(start=date(2026, 9, 1), end=date(2026, 9, 30))
        with pytest.raises(ValueError):
            segments_for_period([], period)


# ---------------------------------------------------------------------------
# Pause-interval overlap — shared between Habit and Allowance.
# ---------------------------------------------------------------------------


class TestPauseOverlap:
    def test_no_overlap_when_pause_ends_before_period_starts(self):
        period = Period(start=date(2026, 8, 10), end=date(2026, 8, 16))
        assert not period_overlaps_pause(period, date(2026, 8, 1), date(2026, 8, 9))

    def test_no_overlap_when_pause_starts_after_period_ends(self):
        period = Period(start=date(2026, 8, 10), end=date(2026, 8, 16))
        assert not period_overlaps_pause(period, date(2026, 8, 17), None)

    def test_overlap_when_pause_fully_contains_period(self):
        period = Period(start=date(2026, 8, 10), end=date(2026, 8, 16))
        assert period_overlaps_pause(period, date(2026, 8, 1), date(2026, 8, 31))

    def test_overlap_when_period_fully_contains_pause(self):
        period = Period(start=date(2026, 8, 1), end=date(2026, 8, 31))
        assert period_overlaps_pause(period, date(2026, 8, 10), date(2026, 8, 12))

    def test_partial_overlap_at_the_start(self):
        period = Period(start=date(2026, 8, 10), end=date(2026, 8, 16))
        assert period_overlaps_pause(period, date(2026, 8, 5), date(2026, 8, 10))

    def test_open_ended_pause_covers_every_period_from_its_start_onward(self):
        far_future = Period(start=date(2030, 1, 1), end=date(2030, 1, 7))
        assert period_overlaps_pause(far_future, date(2026, 1, 1), None)

    def test_open_ended_pause_does_not_cover_a_period_before_it_starts(self):
        period = Period(start=date(2020, 1, 1), end=date(2020, 1, 7))
        assert not period_overlaps_pause(period, date(2026, 1, 1), None)

    def test_any_pause_covers_true_if_any_one_of_several_overlaps(self):
        period = Period(start=date(2026, 8, 10), end=date(2026, 8, 16))
        pauses = [
            (date(2026, 1, 1), date(2026, 1, 31)),
            (date(2026, 8, 12), date(2026, 8, 13)),  # this one overlaps
        ]
        assert any_pause_covers(period, pauses)

    def test_any_pause_covers_false_if_none_overlap(self):
        period = Period(start=date(2026, 8, 10), end=date(2026, 8, 16))
        pauses = [
            (date(2026, 1, 1), date(2026, 1, 31)),
            (date(2026, 9, 1), date(2026, 9, 30)),
        ]
        assert not any_pause_covers(period, pauses)

    def test_a_second_holiday_does_not_erase_the_first(self):
        """Two disjoint intervals must both still be checkable — proves
        the overlap test treats them as independent rows, never a single
        overwritten pair (CONTEXT.md "Pause")."""
        first_holiday = Period(start=date(2026, 3, 1), end=date(2026, 3, 7))
        second_holiday = Period(start=date(2026, 7, 1), end=date(2026, 7, 7))
        pauses = [
            (date(2026, 3, 1), date(2026, 3, 7)),
            (date(2026, 7, 1), date(2026, 7, 7)),
        ]
        assert any_pause_covers(first_holiday, pauses)
        assert any_pause_covers(second_holiday, pauses)
        unrelated = Period(start=date(2026, 5, 1), end=date(2026, 5, 7))
        assert not any_pause_covers(unrelated, pauses)

    def test_nested_pauses_both_still_register(self):
        outer = (date(2026, 1, 1), date(2026, 1, 31))
        inner = (date(2026, 1, 10), date(2026, 1, 12))
        period = Period(start=date(2026, 1, 10), end=date(2026, 1, 12))
        assert any_pause_covers(period, [outer, inner])
        assert any_pause_covers(period, [inner])
