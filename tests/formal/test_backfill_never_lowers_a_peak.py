"""A Backfill never lowers a peak (LVTM-0025, LVTM-0027) -- checked over
generated sequences of real `core` writes, not hand-picked cases.

The promise: an Allowance's Best and the XP peak behind the Level may fall
ONLY on a Correction. Logging -- on time, or late into an already-closed
period (14 D1's Cap backfill) -- and the plain passage of days must never
lower a peak the user has already been shown. "Shown" is the live read
each surface uses: `allowance_log.best_streak(...)`, and
`max(xp_high_water, fresh)` inside `economy_level.level(...)` -- both
`max(stored, fold)`.

Why a Cap and not a Habit: a Habit's fold only ever grows under its
non-Correction writes (a tick adds, a Pause cannot start in the past), so
a peak check there cannot fail -- five mutants of the Habit path all
passed it. A Cap's fold genuinely falls on a late Entry, which is the
whole reason the stored peaks exist; that is where this check bites.

Hypothesis drives one daily Cap of 10 in a fresh migrated DB: log an Entry
on any of the last 10 days, let days pass, void an Entry (a Correction,
which resets the baseline). After every other step, neither shown peak
may be lower than its highest value since the last Correction.

Run:   .venv/bin/python -m pytest tests/formal -q
Skill: .claude/skills/formal-verify-backfill-peaks/SKILL.md
"""
from __future__ import annotations

import sqlite3
import tempfile
from datetime import date, timedelta
from pathlib import Path

import pytest
from hypothesis import HealthCheck, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, precondition, rule

from core import allowance_log
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.db import connect, run_migrations
from core.economy.level import _all_time_positive_xp, xp_high_water
from core.economy.price import round_xp
from core.entries import create_entry, void_entry
from core.sources import Source
from core.units import Unit

START = date(2026, 9, 1)
CAP_BOUND = 10
FITNESS_AREA_ID = 1
LOOKBACK_DAYS = 10


class CapPeaks(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self._dir = tempfile.TemporaryDirectory()
        self.conn: sqlite3.Connection = connect(Path(self._dir.name) / "formal.db")
        run_migrations(self.conn)
        self.today = START
        self.cap_id = create_allowance(
            self.conn, FITNESS_AREA_ID, "Snacks", Direction.CAP, AllowancePeriod.DAY,
            Unit.COUNT, CAP_BOUND, START,
        )
        self.entries: list[int] = []
        self.history: list[str] = []
        self.peak = self.shown()

    def teardown(self) -> None:
        self.conn.close()
        self._dir.cleanup()

    def shown(self) -> dict[str, int]:
        fresh_xp = round_xp(_all_time_positive_xp(self.conn, self.today))
        return {
            "Cap Best": allowance_log.best_streak(self.conn, self.cap_id, self.today),
            "XP peak (Level)": max(xp_high_water(self.conn), fresh_xp),
        }

    def after(self, step: str, *, correction: bool) -> None:
        self.history.append(f"[today {self.today}] {step}")
        shown = self.shown()
        if correction:
            self.peak = shown
            return
        for name, value in shown.items():
            assert value >= self.peak[name], (
                f"{name} fell from {self.peak[name]} to {value} on a non-Correction step.\n"
                "Steps:\n  " + "\n  ".join(self.history)
            )
        self.peak = {k: max(self.peak[k], shown[k]) for k in shown}

    @rule(days=st.integers(min_value=1, max_value=3))
    def days_pass(self, days: int) -> None:
        self.today += timedelta(days=days)
        self.after(f"{days} day(s) pass, nothing logged", correction=False)

    @rule(back=st.integers(min_value=0, max_value=LOOKBACK_DAYS),
          amount=st.integers(min_value=1, max_value=2 * CAP_BOUND))
    def log_entry(self, back: int, amount: int) -> None:
        day = max(START, self.today - timedelta(days=back))
        self.entries.append(
            create_entry(self.conn, amount, Unit.COUNT, day, [self.cap_id], self.today, source=Source.SCRIPT)
        )
        self.after(f"log {amount} Snacks (Cap {CAP_BOUND}/day) for {day}", correction=False)

    @precondition(lambda self: bool(self.entries))
    @rule(data=st.data())
    def void_an_entry(self, data: st.DataObject) -> None:
        entry_id = data.draw(st.sampled_from(self.entries))
        void_entry(self.conn, entry_id, self.today)
        self.entries.remove(entry_id)
        self.after(f"void Snacks entry {entry_id} (Correction)", correction=True)


CapPeaks.TestCase.settings = settings(
    max_examples=300,
    stateful_step_count=30,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)

# ⚠️ FINDING (2026-11-01), kept visible rather than weakened away. The stored
# peaks advance only on a write, and each write advances them from the fold
# AFTER itself. A Cap day that closes under bound with nothing logged raises
# the SHOWN Best/XP (healed on read) without persisting it; a later Entry that
# turns that day into a Breach then drops the shown Best and XP peak.
# `strict=True`: once fixed, this XPASSes and fails the run -- delete the mark.
TestCapPeaks = pytest.mark.xfail(
    strict=True,
    reason="finding: a Cap Entry lowers a Best/XP peak that was only ever healed on read",
)(CapPeaks.TestCase)
