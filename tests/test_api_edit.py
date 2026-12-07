"""PATCH /entities/{kind}/{id} endpoint tests (ticket 32 Phase A)."""
from __future__ import annotations

import sqlite3
from datetime import date


from core.goals import GoalKind, create_goal, get_live_goal_or_raise
from core.habits import ScheduleKind, create_habit
from core.items import Kind, create_item, get_item
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.units import Unit
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute(
        "SELECT id FROM area WHERE label = ?", (label,)
    ).fetchone()["id"]


class TestPatchEntitiesHabit:
    """Test PATCH /entities/habit/{id} endpoint."""

    def test_edits_habit_name(self, conn: sqlite3.Connection, client_factory):
        """Bucket 4: name is editable."""
        fitness_id = _area_id(conn, "Fitness")
        habit_id = create_habit(
            conn, fitness_id, "Original Habit", ScheduleKind.WEEKDAY_SET, date(2026, 9, 1), weekdays=[0, 2, 4]
        )
        client = client_factory(date(2026, 9, 5))

        response = client.patch(f"/entities/habit/{habit_id}", json={"name": "Updated Habit"})
        assert response.status_code == 200
        assert response.json() == {"ok": True}

        row = conn.execute("SELECT name FROM habit WHERE id = ?", (habit_id,)).fetchone()
        assert row["name"] == "Updated Habit"

    def test_edits_habit_area_id(self, conn: sqlite3.Connection, client_factory):
        """Bucket 4: area_id is editable -- test the field changes in the DB."""
        fitness_id = _area_id(conn, "Fitness")
        leisure_id = _area_id(conn, "Leisure")
        habit_id = create_habit(
            conn, fitness_id, "Test Habit", ScheduleKind.WEEKDAY_SET, date(2026, 9, 1), weekdays=[0]
        )
        client = client_factory(date(2026, 9, 5))

        response = client.patch(f"/entities/habit/{habit_id}", json={"area_id": leisure_id})
        assert response.status_code == 200

        row = conn.execute("SELECT area_id FROM habit WHERE id = ?", (habit_id,)).fetchone()
        assert row["area_id"] == leisure_id

    def test_edits_habit_area_id_moves_historical_xp(self, conn: sqlite3.Connection, client_factory):
        """Bucket 4: re-filing an Area moves that entity's ALREADY-EARNED XP
        with it -- LVTM-0024's deliberate exclusion of `area` from the
        versioned set, asserted rather than assumed.

        ⚠️ This test earns real XP first, and that is the whole point. An
        earlier version of it created a Habit with no Completions and then
        asserted `area_share(conn, leisure_id, ...).area_id == leisure_id`
        -- which merely hands an argument back to itself and passes just as
        happily when the fold is broken. With a zero-XP entity there is
        nothing to move, so nothing is proved. The assertion that carries
        the gate is the *share* changing hands: Fitness must give the XP up,
        and Leisure must receive it.
        """
        from core.economy.area import area_share
        from core.habit_log import log_completion

        today = date(2026, 9, 5)
        window_start = date(2026, 9, 1)
        fitness_id = _area_id(conn, "Fitness")
        leisure_id = _area_id(conn, "Leisure")

        habit_id = create_habit(
            conn, fitness_id, "Test Habit", ScheduleKind.WEEKDAY_SET, window_start, weekdays=[0, 2, 4]
        )
        # Wed Sept 2 and Fri Sept 4 are both required days for this schedule.
        log_completion(conn, habit_id, date(2026, 9, 2), today, source=Source.SCRIPT)
        log_completion(conn, habit_id, date(2026, 9, 4), today, source=Source.SCRIPT)

        before_fitness = area_share(conn, fitness_id, window_start, today, today).share
        before_leisure = area_share(conn, leisure_id, window_start, today, today).share
        # Guard the guard: if Fitness didn't actually earn, the move below
        # would be unfalsifiable.
        assert before_fitness > 0, "fixture earned no XP -- the test cannot prove a move"
        assert before_leisure == 0

        client = client_factory(today)
        response = client.patch(f"/entities/habit/{habit_id}", json={"area_id": leisure_id})
        assert response.status_code == 200

        row = conn.execute("SELECT area_id FROM habit WHERE id = ?", (habit_id,)).fetchone()
        assert row["area_id"] == leisure_id

        after_fitness = area_share(conn, fitness_id, window_start, today, today).share
        after_leisure = area_share(conn, leisure_id, window_start, today, today).share

        # The XP did not merely get counted somewhere new -- it left Fitness.
        assert after_fitness == 0, f"Fitness kept its share ({after_fitness}) after re-filing"
        assert after_leisure == before_fitness, (
            f"Leisure got {after_leisure}, expected the {before_fitness} Fitness gave up"
        )

    def test_refuses_schedule_kind_edit_with_message(self, conn: sqlite3.Connection, client_factory):
        """Bucket 2: schedule_kind is refused with archive-and-recreate message."""
        fitness_id = _area_id(conn, "Fitness")
        habit_id = create_habit(
            conn, fitness_id, "Test Habit", ScheduleKind.WEEKDAY_SET, date(2026, 9, 1), weekdays=[0]
        )
        client = client_factory(date(2026, 9, 5))

        response = client.patch(
            f"/entities/habit/{habit_id}",
            json={"schedule_kind": "n_per_week"}
        )
        assert response.status_code == 400
        detail = response.json()["detail"]
        assert "archive" in detail.lower() and "create" in detail.lower()
        assert "schedule_kind" in detail.lower()


class TestNoSilentSuccess:
    """A PATCH must never answer `200 {"ok": true}` having written nothing.

    ⚠️ These cover the failure mode the whole refusal machinery exists to
    prevent, and each one was a live false success before this test class:

    - The refusal maps are keyed by *kind*, so a field belonging to a
      DIFFERENT kind matched no bucket, fell through every check, and
      reached `_edit_habit` — which forwards only `name`/`area_id` and
      drops the rest. `PATCH /entities/habit/{id} {"target_date": ...}`
      returned 200 having done nothing at all.
    - `bound` was declared `str | None`, so the natural integer form
      `{"bound": 999999}` was rejected by Pydantic as a *type* error
      before the handler ran, and the caller got "Input should be a valid
      string" rather than the message naming the Supersede route.

    A false success is the worst of the three outcomes: a refusal teaches,
    a missing field reads as an oversight, but `{"ok": true}` actively
    asserts a write that never happened.
    """

    def test_foreign_field_is_refused_not_silently_dropped(
        self, conn: sqlite3.Connection, client_factory
    ):
        fitness_id = _area_id(conn, "Fitness")
        habit_id = create_habit(
            conn, fitness_id, "Test Habit", ScheduleKind.WEEKDAY_SET, date(2026, 9, 1), weekdays=[0]
        )
        client = client_factory(date(2026, 9, 5))

        for field, value in (
            ("target_date", "2030-01-01"),   # a Goal field
            ("start_value", "5"),            # a Goal field
            ("bound", 999999),               # an Allowance field, sent as an int
            ("status", "done"),              # a Task field
        ):
            response = client.patch(f"/entities/habit/{habit_id}", json={field: value})
            assert response.status_code == 400, (
                f"{field}={value!r} on a habit returned "
                f"{response.status_code} {response.json()} — a silent no-op"
            )
            assert field in response.json()["detail"]

    def test_versioned_field_refusal_survives_a_non_string_value(
        self, conn: sqlite3.Connection, client_factory
    ):
        """The refusal must reach the caller even when the value's type is
        'wrong' — the type is not the point, the route is."""
        fitness_id = _area_id(conn, "Fitness")
        allowance_id = create_allowance(
            conn, fitness_id, "Test Cap", Direction.CAP, AllowancePeriod.DAY,
            Unit.USD, 5000, date(2026, 9, 1),
        )
        client = client_factory(date(2026, 9, 5))

        response = client.patch(f"/entities/allowance/{allowance_id}", json={"bound": 999999})

        assert response.status_code == 400
        detail = response.json()["detail"]
        assert "versioned" in detail.lower()
        assert "/allowances/" in detail and "versions" in detail

    def test_bound_is_unchanged_after_a_refused_patch(
        self, conn: sqlite3.Connection, client_factory
    ):
        """The refusal is only meaningful if the write really didn't land."""
        from core.allowances import bound_versions_for

        fitness_id = _area_id(conn, "Fitness")
        allowance_id = create_allowance(
            conn, fitness_id, "Test Cap", Direction.CAP, AllowancePeriod.DAY,
            Unit.USD, 5000, date(2026, 9, 1),
        )
        client = client_factory(date(2026, 9, 5))

        client.patch(f"/entities/allowance/{allowance_id}", json={"bound": 999999})

        versions = bound_versions_for(conn, allowance_id)
        assert [v["amount"] for v in versions] == [5000]


class TestBucket1Refusals:
    """Test that Bucket 1 (versioned) fields are refused with helpful messages."""

    def test_refuses_allowance_bound_edit_with_version_route_message(self, conn: sqlite3.Connection, client_factory):
        """Bucket 1: bound is versioned and must be edited through version routes."""
        fitness_id = _area_id(conn, "Fitness")
        allowance_id = create_allowance(
            conn,
            fitness_id,
            "Test Cap",
            Direction.CAP,
            AllowancePeriod.DAY,
            Unit.USD,
            5000,
            date(2026, 9, 1),
        )
        client = client_factory(date(2026, 9, 5))

        response = client.patch(
            f"/entities/allowance/{allowance_id}",
            json={"bound": "6000"}
        )
        assert response.status_code == 400
        detail = response.json()["detail"]
        assert "versioned" in detail.lower()
        assert "/allowances/" in detail and "versions" in detail

    def test_refuses_habit_schedule_edit_with_version_route_message(self, conn: sqlite3.Connection, client_factory):
        """Bucket 1: schedule is versioned and must be edited through version routes."""
        fitness_id = _area_id(conn, "Fitness")
        habit_id = create_habit(
            conn, fitness_id, "Test Habit", ScheduleKind.WEEKDAY_SET, date(2026, 9, 1), weekdays=[0, 2, 4]
        )
        client = client_factory(date(2026, 9, 5))

        response = client.patch(
            f"/entities/habit/{habit_id}",
            json={"schedule": "1,3,5"}
        )
        assert response.status_code == 400
        detail = response.json()["detail"]
        assert "versioned" in detail.lower()
        assert "/habits/" in detail and "versions" in detail

    def test_refuses_task_due_date_edit_with_version_route_message(self, conn: sqlite3.Connection, client_factory):
        """Bucket 1: due_date is versioned and must be edited through version routes."""
        fitness_id = _area_id(conn, "Fitness")
        task_id = create_item(conn, Kind.TASK, "Test Task", fitness_id, due_date=date(2026, 9, 5), source=Source.SCRIPT)
        client = client_factory(date(2026, 9, 5))

        response = client.patch(
            f"/entities/task/{task_id}",
            json={"due_date": "2026-09-10"}
        )
        assert response.status_code == 400
        detail = response.json()["detail"]
        assert "versioned" in detail.lower()
        assert "/tasks/" in detail and "due-dates" in detail


class TestPatchEntitiesAllowance:
    """Test PATCH /entities/allowance/{id} endpoint."""

    def test_edits_allowance_name(self, conn: sqlite3.Connection, client_factory):
        """Bucket 4: name is editable."""
        fitness_id = _area_id(conn, "Fitness")
        allowance_id = create_allowance(
            conn,
            fitness_id,
            "Original Cap",
            Direction.CAP,
            AllowancePeriod.DAY,
            Unit.USD,
            5000,  # $50.00
            date(2026, 9, 1),
        )
        client = client_factory(date(2026, 9, 5))

        response = client.patch(f"/entities/allowance/{allowance_id}", json={"name": "Updated Cap"})
        assert response.status_code == 200

        row = conn.execute("SELECT name FROM allowance WHERE id = ?", (allowance_id,)).fetchone()
        assert row["name"] == "Updated Cap"

    def test_refuses_direction_edit(self, conn: sqlite3.Connection, client_factory):
        """Bucket 2: direction is refused."""
        fitness_id = _area_id(conn, "Fitness")
        allowance_id = create_allowance(
            conn,
            fitness_id,
            "Test Cap",
            Direction.CAP,
            AllowancePeriod.DAY,
            Unit.USD,
            5000,
            date(2026, 9, 1),
        )
        client = client_factory(date(2026, 9, 5))

        response = client.patch(
            f"/entities/allowance/{allowance_id}",
            json={"direction": "floor"}
        )
        assert response.status_code == 400
        detail = response.json()["detail"]
        assert "archive" in detail.lower() and "direction" in detail.lower()

    def test_refuses_period_edit(self, conn: sqlite3.Connection, client_factory):
        """Bucket 2: period is refused."""
        fitness_id = _area_id(conn, "Fitness")
        allowance_id = create_allowance(
            conn,
            fitness_id,
            "Test Cap",
            Direction.CAP,
            AllowancePeriod.DAY,
            Unit.USD,
            5000,
            date(2026, 9, 1),
        )
        client = client_factory(date(2026, 9, 5))

        response = client.patch(
            f"/entities/allowance/{allowance_id}",
            json={"period": "week"}
        )
        assert response.status_code == 400
        detail = response.json()["detail"]
        assert "archive" in detail.lower() and "period" in detail.lower()

    def test_refuses_unit_edit(self, conn: sqlite3.Connection, client_factory):
        """Bucket 2: unit is refused."""
        fitness_id = _area_id(conn, "Fitness")
        allowance_id = create_allowance(
            conn,
            fitness_id,
            "Test Cap",
            Direction.CAP,
            AllowancePeriod.DAY,
            Unit.USD,
            5000,
            date(2026, 9, 1),
        )
        client = client_factory(date(2026, 9, 5))

        response = client.patch(
            f"/entities/allowance/{allowance_id}",
            json={"unit": "OUNCES"}
        )
        assert response.status_code == 400
        detail = response.json()["detail"]
        assert "archive" in detail.lower() and "unit" in detail.lower()


class TestPatchEntitiesGoal:
    """Test PATCH /entities/goal/{id} endpoint."""

    def test_edits_goal_name(self, conn: sqlite3.Connection, client_factory):
        """Bucket 4: name is editable."""
        fitness_id = _area_id(conn, "Fitness")
        goal_id = create_goal(conn, fitness_id, "Original Goal", GoalKind.OPEN_ENDED)
        client = client_factory(date(2026, 9, 5))

        response = client.patch(f"/entities/goal/{goal_id}", json={"name": "Updated Goal"})
        assert response.status_code == 200

        row = get_live_goal_or_raise(conn, goal_id)
        assert row["name"] == "Updated Goal"

    def test_edits_goal_area_id(self, conn: sqlite3.Connection, client_factory):
        """Bucket 4: area_id is editable."""
        fitness_id = _area_id(conn, "Fitness")
        leisure_id = _area_id(conn, "Leisure")
        goal_id = create_goal(conn, fitness_id, "Test Goal", GoalKind.OPEN_ENDED)
        client = client_factory(date(2026, 9, 5))

        response = client.patch(f"/entities/goal/{goal_id}", json={"area_id": leisure_id})
        assert response.status_code == 200

        row = get_live_goal_or_raise(conn, goal_id)
        assert row["area_id"] == leisure_id

    def _measured_goal(self, conn: sqlite3.Connection) -> int:
        """⚠️ A **measured** Goal, deliberately. Earlier versions of the two
        tests below created a plain Open-ended Goal (no unit, no
        measure_kind, both values NULL) and then set `start_value` alone --
        which left `start_value=100, target_value=NULL` and is precisely the
        all-or-nothing violation ticket 25 forbids. They passed only because
        `edit_goal` was missing the guard; they were encoding the bug as the
        expected behaviour. Editing these fields is legitimate on a Goal
        that actually has a measure, which is what the gate line means."""
        from core.goals import MeasureKind
        from core.units import Unit

        return create_goal(
            conn, _area_id(conn, "Fitness"), "Test Goal", GoalKind.OPEN_ENDED,
            unit=Unit.POUNDS, measure_kind=MeasureKind.LEVEL,
            start_value=2150, target_value=2000,
        )

    def test_edits_goal_start_value(self, conn: sqlite3.Connection, client_factory):
        """Bucket 4: start_value is editable on a measured Goal."""
        goal_id = self._measured_goal(conn)
        client = client_factory(date(2026, 9, 5))

        response = client.patch(f"/entities/goal/{goal_id}", json={"start_value": "2200"})
        assert response.status_code == 200

        row = get_live_goal_or_raise(conn, goal_id)
        assert row["start_value"] == 2200

    def test_edits_goal_target_value(self, conn: sqlite3.Connection, client_factory):
        """Bucket 4: target_value is editable on a measured Goal."""
        goal_id = self._measured_goal(conn)
        client = client_factory(date(2026, 9, 5))

        response = client.patch(f"/entities/goal/{goal_id}", json={"target_value": "1900"})
        assert response.status_code == 200

        row = get_live_goal_or_raise(conn, goal_id)
        assert row["target_value"] == 1900

    def test_refuses_an_edit_that_would_collapse_the_progress_denominator(
        self, conn: sqlite3.Connection, client_factory
    ):
        """The `core` guard must surface as a clean 400, not a 500 -- and
        certainly not a 200 that poisons every Goal widget on later reads."""
        goal_id = self._measured_goal(conn)
        client = client_factory(date(2026, 9, 5))

        response = client.patch(f"/entities/goal/{goal_id}", json={"target_value": "2150"})

        assert response.status_code == 400
        assert "differ" in response.json()["detail"]

    def test_edits_goal_review_cadence_days(self, conn: sqlite3.Connection, client_factory):
        """Bucket 4: review_cadence_days is editable."""
        fitness_id = _area_id(conn, "Fitness")
        goal_id = create_goal(conn, fitness_id, "Test Goal", GoalKind.OPEN_ENDED)
        client = client_factory(date(2026, 9, 5))

        response = client.patch(f"/entities/goal/{goal_id}", json={"review_cadence_days": 14})
        assert response.status_code == 200

        row = get_live_goal_or_raise(conn, goal_id)
        assert row["review_cadence_days"] == 14

    def test_refuses_target_date_edit_with_extend_message(self, conn: sqlite3.Connection, client_factory):
        """Bucket 3: target_date is refused, pointing at extend_goal."""
        from core.goals_convert import convert_to_dated

        fitness_id = _area_id(conn, "Fitness")
        goal_id = create_goal(conn, fitness_id, "Test Goal", GoalKind.OPEN_ENDED)
        convert_to_dated(conn, goal_id, target_date=date(2026, 12, 31), today=date(2026, 9, 1))
        client = client_factory(date(2026, 9, 5))

        response = client.patch(
            f"/entities/goal/{goal_id}",
            json={"target_date": "2026-10-31"}
        )
        assert response.status_code == 400
        detail = response.json()["detail"]
        assert "extend_goal" in detail.lower() or "extend" in detail.lower()
        assert "slip_count" in detail.lower()

    def test_proves_goal_target_date_edit_bypasses_slip_count(self, conn: sqlite3.Connection, client_factory):
        """Prove that target_date PATCH cannot bypass slip_count cap (the key test)."""
        from core.goal_extensions import extend_goal, slip_count
        from core.goals_convert import convert_to_dated

        today = date(2026, 9, 5)
        fitness_id = _area_id(conn, "Fitness")
        goal_id = create_goal(conn, fitness_id, "Test Goal", GoalKind.OPEN_ENDED)
        # Start with a target_date of 2026-09-10, then extend it 3 times
        convert_to_dated(conn, goal_id, target_date=date(2026, 9, 10), today=date(2026, 9, 1))
        client = client_factory(today)

        # Use extend_goal to increment slip_count to 3
        extend_goal(conn, goal_id, date(2026, 9, 20), "ext 1", today)
        extend_goal(conn, goal_id, date(2026, 10, 1), "ext 2", today)
        extend_goal(conn, goal_id, date(2026, 10, 15), "ext 3", today)

        # Verify slip_count is now 3
        slip_count_before = slip_count(conn, goal_id)
        assert slip_count_before == 3

        # Attempt a PATCH to target_date should be rejected, not allowed
        response = client.patch(
            f"/entities/goal/{goal_id}",
            json={"target_date": "2026-11-30"}
        )
        assert response.status_code == 400
        assert "slip_count" in response.json()["detail"].lower()

        # Verify slip_count didn't change
        slip_count_after = slip_count(conn, goal_id)
        assert slip_count_after == slip_count_before

    def test_refuses_goal_kind_edit(self, conn: sqlite3.Connection, client_factory):
        """Bucket 3: kind is refused."""
        fitness_id = _area_id(conn, "Fitness")
        goal_id = create_goal(conn, fitness_id, "Test Goal", GoalKind.OPEN_ENDED)
        client = client_factory(date(2026, 9, 5))

        response = client.patch(
            f"/entities/goal/{goal_id}",
            json={"kind": "dated"}
        )
        assert response.status_code == 400
        detail = response.json()["detail"]
        assert "convert_to_dated" in detail.lower() or "kind" in detail.lower()

    def test_refuses_goal_achieved_at_edit(self, conn: sqlite3.Connection, client_factory):
        """Bucket 3: achieved_at is refused."""
        fitness_id = _area_id(conn, "Fitness")
        goal_id = create_goal(conn, fitness_id, "Test Goal", GoalKind.OPEN_ENDED)
        client = client_factory(date(2026, 9, 5))

        response = client.patch(
            f"/entities/goal/{goal_id}",
            json={"achieved_at": "2026-09-05"}
        )
        assert response.status_code == 400
        detail = response.json()["detail"]
        assert "mark_achieved" in detail.lower() or "achieved_at" in detail.lower()

    def test_refuses_goal_missed_at_edit(self, conn: sqlite3.Connection, client_factory):
        """Bucket 3: missed_at is refused."""
        fitness_id = _area_id(conn, "Fitness")
        goal_id = create_goal(conn, fitness_id, "Test Goal", GoalKind.OPEN_ENDED)
        client = client_factory(date(2026, 9, 5))

        response = client.patch(
            f"/entities/goal/{goal_id}",
            json={"missed_at": "2026-09-05"}
        )
        assert response.status_code == 400
        detail = response.json()["detail"]
        assert "mark_missed" in detail.lower() or "missed_at" in detail.lower()

    def test_refuses_measure_kind_edit(self, conn: sqlite3.Connection, client_factory):
        """Bucket 2: measure_kind is refused."""
        fitness_id = _area_id(conn, "Fitness")
        goal_id = create_goal(conn, fitness_id, "Test Goal", GoalKind.OPEN_ENDED)
        client = client_factory(date(2026, 9, 5))

        response = client.patch(
            f"/entities/goal/{goal_id}",
            json={"measure_kind": "sum"}
        )
        assert response.status_code == 400
        detail = response.json()["detail"]
        assert "archive" in detail.lower() and "measure_kind" in detail.lower()

    def test_refuses_unit_edit(self, conn: sqlite3.Connection, client_factory):
        """Bucket 2: unit is refused."""
        fitness_id = _area_id(conn, "Fitness")
        goal_id = create_goal(conn, fitness_id, "Test Goal", GoalKind.OPEN_ENDED)
        client = client_factory(date(2026, 9, 5))

        response = client.patch(
            f"/entities/goal/{goal_id}",
            json={"unit": "LB"}
        )
        assert response.status_code == 400
        detail = response.json()["detail"]
        assert "archive" in detail.lower() and "unit" in detail.lower()


class TestPatchEntitiesTask:
    """Test PATCH /entities/task/{id} endpoint."""

    def test_edits_task_body(self, conn: sqlite3.Connection, client_factory):
        """Bucket 4: body is editable."""
        fitness_id = _area_id(conn, "Fitness")
        task_id = create_item(conn, Kind.TASK, "Original Task", fitness_id, source=Source.SCRIPT)
        client = client_factory(date(2026, 9, 5))

        response = client.patch(f"/entities/task/{task_id}", json={"body": "Updated Task"})
        assert response.status_code == 200

        row = get_item(conn, task_id)
        assert row["body"] == "Updated Task"

    def test_edits_task_area_id(self, conn: sqlite3.Connection, client_factory):
        """Bucket 4: area_id is editable."""
        fitness_id = _area_id(conn, "Fitness")
        leisure_id = _area_id(conn, "Leisure")
        task_id = create_item(conn, Kind.TASK, "Test Task", fitness_id, source=Source.SCRIPT)
        client = client_factory(date(2026, 9, 5))

        response = client.patch(f"/entities/task/{task_id}", json={"area_id": leisure_id})
        assert response.status_code == 200

        row = get_item(conn, task_id)
        assert row["area_id"] == leisure_id

    def test_refuses_task_status_edit(self, conn: sqlite3.Connection, client_factory):
        """Bucket 3: status is refused."""
        fitness_id = _area_id(conn, "Fitness")
        task_id = create_item(conn, Kind.TASK, "Test Task", fitness_id, source=Source.SCRIPT)
        client = client_factory(date(2026, 9, 5))

        response = client.patch(
            f"/entities/task/{task_id}",
            json={"status": "Done"}
        )
        assert response.status_code == 400
        detail = response.json()["detail"]
        assert "complete_task" in detail.lower() or "status" in detail.lower()


class TestTaskDueDateRoutes:
    """Test Task due-date versioning routes (POST/PATCH /tasks/{id}/due-dates)."""

    def test_task_supersede_due_date_lands_next_day(self, conn: sqlite3.Connection, client_factory):
        """POST /tasks/{id}/due-dates (Supersede) lands at next-day boundary."""
        fitness_id = _area_id(conn, "Fitness")
        task_id = create_item(conn, Kind.TASK, "Test Task", fitness_id, due_date=date(2026, 9, 5), source=Source.SCRIPT)
        client = client_factory(date(2026, 9, 5))

        # Supersede (append) the due date for tomorrow
        response = client.post(
            f"/tasks/{task_id}/due-dates",
            json={"due_date": "2026-09-10"}
        )
        assert response.status_code == 201
        data = response.json()
        assert "effective_from" in data

        # Check it's at the next-day boundary (2026-09-06, not 2026-09-05)
        assert data["effective_from"] == "2026-09-06"

    def test_task_correct_due_date_edits_in_place(self, conn: sqlite3.Connection, client_factory):
        """PATCH /tasks/{id}/due-dates/{version_id} (Correct) edits in place."""
        fitness_id = _area_id(conn, "Fitness")
        task_id = create_item(conn, Kind.TASK, "Test Task", fitness_id, due_date=date(2026, 9, 5), source=Source.SCRIPT)
        client = client_factory(date(2026, 9, 5))

        # Get the first version
        response = client.get(f"/tasks/{task_id}/due-dates")
        versions = response.json()
        assert len(versions) >= 1
        version_id = versions[0]["id"]

        # Correct it (edit in place)
        response = client.patch(
            f"/tasks/{task_id}/due-dates/{version_id}",
            json={"version_id": version_id, "due_date": "2026-09-15"}
        )
        assert response.status_code == 200

    def test_task_due_dates_are_versioned_separately_from_supersede_and_correct(
        self, conn: sqlite3.Connection, client_factory
    ):
        """Prove Supersede and Correct are two separate routes (LVTM-0025)."""
        fitness_id = _area_id(conn, "Fitness")
        task_id = create_item(conn, Kind.TASK, "Test Task", fitness_id, source=Source.SCRIPT)
        client = client_factory(date(2026, 9, 5))

        # First, establish a due date via Supersede (POST)
        response = client.post(
            f"/tasks/{task_id}/due-dates",
            json={"due_date": "2026-09-10"}
        )
        assert response.status_code == 201
        assert response.json()["effective_from"] == "2026-09-05"  # min(today, due_date) for first

        # Get the version ID
        response = client.get(f"/tasks/{task_id}/due-dates")
        version_id = response.json()[0]["id"]

        # Now Correct it (PATCH) -- should edit in place, not append
        response = client.patch(
            f"/tasks/{task_id}/due-dates/{version_id}",
            json={"version_id": version_id, "due_date": "2026-09-12"}
        )
        assert response.status_code == 200

        # Verify there's still only one version
        response = client.get(f"/tasks/{task_id}/due-dates")
        versions = response.json()
        assert len(versions) == 1
        assert versions[0]["value"] == "2026-09-12"
