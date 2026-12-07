"""Ticket 169: a Standing fact is added and retired only by an approved Change
set line, comes only from the user's own words, and a line may cite one."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.change_sets.approve import Applied, Refused, approve_change_set
from core.change_sets.store import ChangeSetRefused, ProposedLine, get_change_set, propose_change_set
from core.sources import Source
from core.standing_facts import get_fact, live_facts, retire_fact

TODAY = date(2026, 12, 6)
PERSONAL = 5
BIKE = {"statement": "prefers the bike to running",
        "quote": "I hate running, keep cardio on the bike", "said_on": "2026-12-06"}


def _add(payload: dict = BIKE, source: str = "chat") -> ProposedLine:
    return ProposedLine("standing_fact_add", payload, "you said so", source)


def _task(body: str = "Book a bike fit", source: str = "chat", fact_id: int | None = None) -> ProposedLine:
    return ProposedLine("task_create", {"area_id": PERSONAL, "body": body}, "fits what you said",
                        source, fact_id)


def _approved(conn: sqlite3.Connection, *lines: ProposedLine) -> int:
    set_id = propose_change_set(conn, "facts", list(lines), TODAY)
    assert isinstance(approve_change_set(conn, set_id, TODAY, Source.WEB), Applied)
    return set_id


def _fact(conn: sqlite3.Connection, payload: dict = BIKE) -> int:
    _approved(conn, _add(payload))
    return max(fact.id for fact in live_facts(conn))


def _line_id(conn: sqlite3.Connection, set_id: int, position: int = 1) -> int:
    return conn.execute("SELECT id FROM change_set_line WHERE change_set_id = ? AND position = ?",
                        (set_id, position)).fetchone()[0]


def _count(conn: sqlite3.Connection, table: str) -> int:
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_add_through_a_change_set_end_to_end(conn):
    set_id = _approved(conn, _add())
    [fact] = live_facts(conn)
    assert (fact.statement, fact.quote, fact.said_on) == (
        "prefers the bike to running", "I hate running, keep cardio on the bike", date(2026, 12, 6))
    assert fact.added_by_line_id == _line_id(conn, set_id)
    assert get_change_set(conn, set_id).lines[0].applied_entity_id == fact.id


def test_every_live_fact_row_names_the_line_that_added_it(conn):
    set_id = _approved(conn, _add(), _add({**BIKE, "statement": "budget is tight until March",
                                           "quote": "money is tight till March"}))
    rows = conn.execute("SELECT added_by_line_id FROM standing_fact_live ORDER BY id").fetchall()
    assert [row[0] for row in rows] == [_line_id(conn, set_id, 1), _line_id(conn, set_id, 2)]


def test_retire_through_a_change_set_end_to_end(conn):
    fact_id = _fact(conn)
    set_id = _approved(conn, ProposedLine("standing_fact_retire", {"fact_id": fact_id},
                                          "you said you run now", "chat"))
    assert live_facts(conn) == []
    retired = get_fact(conn, fact_id)
    assert retired.retired_at is not None
    assert retired.retired_by_line_id == _line_id(conn, set_id)


@pytest.mark.parametrize("source", ["log", "standing_fact"])
def test_a_fact_can_only_come_from_the_users_own_words(conn, source):
    fact_id = _fact(conn) if source == "standing_fact" else None
    line = ProposedLine("standing_fact_add", BIKE, "you ran 0 of 8 weeks", source, fact_id)
    with pytest.raises(ChangeSetRefused) as refused:
        propose_change_set(conn, "facts", [_task(), line], TODAY)
    assert refused.value.position == 2
    assert "chat" in refused.value.message
    assert _count(conn, "change_set") == (1 if fact_id else 0)


def test_a_fact_said_in_the_future_is_refused(conn):
    with pytest.raises(ChangeSetRefused) as refused:
        propose_change_set(conn, "facts", [_add({**BIKE, "said_on": "2026-12-07"})], TODAY)
    assert refused.value.position == 1
    assert "2026-12-07" in refused.value.message


@pytest.mark.parametrize("field", ["statement", "quote"])
def test_a_fact_needs_a_statement_and_a_quote(conn, field):
    with pytest.raises(ChangeSetRefused):
        propose_change_set(conn, "facts", [_add({**BIKE, field: "  "})], TODAY)


def test_retiring_a_retired_or_unknown_fact_is_refused(conn):
    fact_id = _fact(conn)
    retire = ProposedLine("standing_fact_retire", {"fact_id": fact_id}, "you said so", "chat")
    _approved(conn, retire)
    for missing, why in ((fact_id, "is not live"), (999, "does not exist")):
        with pytest.raises(ChangeSetRefused) as refused:
            propose_change_set(conn, "again", [ProposedLine(
                "standing_fact_retire", {"fact_id": missing}, "you said so", "chat")], TODAY)
        assert refused.value.position == 1 and why in refused.value.message


def test_retire_fact_refuses_directly_too(conn):
    fact_id = _fact(conn)
    retire_fact(conn, fact_id, None)
    with pytest.raises(ValueError, match="not live"):
        retire_fact(conn, fact_id, None)


def test_the_dry_run_writes_no_fact_to_live(conn):
    propose_change_set(conn, "facts", [_add()], TODAY)
    assert _count(conn, "standing_fact") == 0


def test_impact_texts(conn):
    set_id = propose_change_set(conn, "facts", [_add()], TODAY)
    assert get_change_set(conn, set_id).lines[0].shown_impact == (
        'Remember: "prefers the bike to running" — you said (2026-12-06): '
        '"I hate running, keep cardio on the bike".'
    )
    fact_id = _fact(conn)
    set_id = propose_change_set(conn, "forget", [ProposedLine(
        "standing_fact_retire", {"fact_id": fact_id}, "you said so", "chat")], TODAY)
    assert get_change_set(conn, set_id).lines[0].shown_impact == (
        'Forget: "prefers the bike to running" (remembered since 2026-12-06).'
    )


def test_a_line_citing_a_live_fact_stores_it(conn):
    fact_id = _fact(conn)
    set_id = propose_change_set(conn, "bike", [_task(source="standing_fact", fact_id=fact_id)], TODAY)
    assert get_change_set(conn, set_id).lines[0].reason_fact_id == fact_id
    assert conn.execute("SELECT reason_fact_id FROM change_set_line WHERE id = ?",
                        (_line_id(conn, set_id),)).fetchone()[0] == fact_id


def test_citing_needs_a_live_fact(conn):
    fact_id = _fact(conn)
    for bad in (None, 999):
        with pytest.raises(ChangeSetRefused) as refused:
            propose_change_set(conn, "bike", [_task(source="standing_fact", fact_id=bad)], TODAY)
        assert refused.value.position == 1
    retire_fact(conn, fact_id, None)
    with pytest.raises(ChangeSetRefused, match="not live"):
        propose_change_set(conn, "bike", [_task(source="standing_fact", fact_id=fact_id)], TODAY)


@pytest.mark.parametrize("source", ["log", "chat"])
def test_other_sources_may_not_cite_a_fact(conn, source):
    fact_id = _fact(conn)
    with pytest.raises(ChangeSetRefused) as refused:
        propose_change_set(conn, "bike", [_task(source=source, fact_id=fact_id)], TODAY)
    assert refused.value.position == 1 and "reason_fact_id" in refused.value.message


def test_a_fact_retired_after_proposing_refuses_approval(conn):
    fact_id = _fact(conn)
    set_id = propose_change_set(conn, "bike", [
        _task("Post a parcel"), _task(source="standing_fact", fact_id=fact_id),
    ], TODAY)
    retire_fact(conn, fact_id, None)
    result = approve_change_set(conn, set_id, TODAY, Source.WEB)
    assert isinstance(result, Refused)
    assert result.position == 2 and "cites a retired fact" in result.message
    assert _count(conn, "item") == 0, "nothing applied"
    assert get_change_set(conn, set_id).status.value == "pending"


def test_a_deselected_line_citing_a_retired_fact_does_not_block(conn):
    from core.change_sets.store import set_line_selected
    fact_id = _fact(conn)
    set_id = propose_change_set(conn, "bike", [
        _task("Post a parcel"), _task(source="standing_fact", fact_id=fact_id),
    ], TODAY)
    retire_fact(conn, fact_id, None)
    set_line_selected(conn, set_id, 2, False)
    assert isinstance(approve_change_set(conn, set_id, TODAY, Source.WEB), Applied)
