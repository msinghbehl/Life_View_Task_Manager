"""⚠️ The count test, and the reason this phase exists: exactly three
push kinds are producible, and a fourth is structurally unreachable
(LVTM-0015)."""
from __future__ import annotations

import ast
import sqlite3
from datetime import date
from pathlib import Path

from core.allowances import AllowancePeriod, Direction, create_allowance
from core.entries import create_entry
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.units import Unit
from notifier_ops.checkin import build_checkin
from notifier_ops.last_call import build_last_call
from notifier_ops.messages import CheckinPush, CountdownPush, LastCallPush, PushKind, ReminderPush
from core.sources import Source


class TestExactlyFourPushKinds:
    def test_push_kind_has_exactly_four_members(self):
        assert [k.value for k in PushKind] == ["checkin", "last_call", "reminder", "countdown"]

    def test_every_push_dataclass_is_tagged_with_a_pushkind_field(self):
        assert CheckinPush.__dataclass_fields__["kind"].type == "PushKind"
        assert LastCallPush.__dataclass_fields__["kind"].type == "PushKind"
        assert ReminderPush.__dataclass_fields__["kind"].type == "PushKind"
        assert CountdownPush.__dataclass_fields__["kind"].type == "PushKind"

    def test_only_one_construction_site_exists_per_push_kind(self):
        """Walks every `.py` file under `notifier_ops/` and finds every
        call that constructs a `CheckinPush`/`LastCallPush`/`ReminderPush`/`CountdownPush`
        -- there must be exactly one construction site per kind, in the
        module this phase names for it. A fourth push *kind* would need
        either a fourth dataclass (caught above) or a second construction
        site for an existing one (caught here)."""
        package_dir = Path(__file__).resolve().parent.parent / "notifier_ops"
        construction_sites: dict[str, list[str]] = {
            "CheckinPush": [],
            "LastCallPush": [],
            "ReminderPush": [],
            "CountdownPush": [],
        }

        for path in package_dir.glob("*.py"):
            tree = ast.parse(path.read_text())
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id in construction_sites
                ):
                    construction_sites[node.func.id].append(path.name)

        assert construction_sites["CheckinPush"] == ["checkin.py"]
        assert construction_sites["LastCallPush"] == ["last_call.py"]
        assert construction_sites["ReminderPush"] == ["reminder.py"]
        assert construction_sites["CountdownPush"] == ["countdown_push.py"]


class TestFactsNeverPush:
    """A level-up, a Breach and a completed streak milestone each
    produce zero calls to any push-sending function -- they only ever
    appear inside a Receipt (phase 8) or a screen (phase 7/API), never a
    push built by this package."""

    def test_a_level_up_causing_completion_produces_no_push(self, conn: sqlite3.Connection):
        area_id = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
        habit_id = create_habit(
            conn, area_id, "Gym", ScheduleKind.WEEKDAY_SET, date(2026, 8, 1), weekdays=frozenset(range(7))
        )
        # A completion (which may cause a level-up on its own receipt) is
        # not itself a candidate for either push -- it is MET, not a
        # repair/prevent/exit question, and Last Call only fires on
        # something genuinely at risk.
        log_completion(conn, habit_id, date(2026, 8, 1), date(2026, 8, 1), source=Source.SCRIPT)
        # ⚠️ Ticket 105 / LVTM-0031 makes both pushes send daily, so
        # `is None` no longer states the rule this class exists to
        # protect. The rule itself is UNCHANGED and is asserted directly:
        # a fact never becomes a QUESTION. The level-up rides a line, as
        # LVTM-0015 always allowed ("facts go to a Check-in line"), and
        # manufactures nothing to answer.
        last_call = build_last_call(conn, date(2026, 8, 1))
        checkin = build_checkin(conn, date(2026, 8, 1))
        assert last_call is not None and last_call.question_bubbles == ()
        assert checkin is not None and checkin.question_bubbles == ()

    def test_a_breach_produces_no_push(self, conn: sqlite3.Connection):
        area_id = conn.execute("SELECT id FROM area WHERE label = 'Financial'").fetchone()["id"]
        allowance_id = create_allowance(
            conn, area_id, "Groceries", Direction.CAP, AllowancePeriod.DAY, Unit.USD, 100, date(2026, 8, 1)
        )
        create_entry(conn, 100000, Unit.USD, date(2026, 8, 1), [allowance_id], date(2026, 8, 1), source=Source.SCRIPT)
        # The breach is announced on the write's own receipt (04 D7),
        # never re-announced by either push: a Cap breach is not a
        # backfill/review/overdue candidate (an unlogged Cap period closes
        # `met`, not `failed` -- this phase's own documented scoping), nor
        # an at-risk Last Call candidate (only a Floor "closes un-met";
        # a Cap breach already happened and decays into nothing further).
        assert build_last_call(conn, date(2026, 8, 1)) is None
        assert build_checkin(conn, date(2026, 8, 1)) is None
