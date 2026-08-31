"""Id prefixes (04 D4; CONTEXT.md "Id prefix"): a bare number is an Item;
`G`/`H`/`A`/`E` prefix Goal/Habit/Allowance/Entry, case-insensitively. A
pure parsing function -- no DB access, no fixtures needed."""
from __future__ import annotations

import pytest

from bot_ops.ids import EntityRef, EntityTable, parse_ref


class TestParseRef:
    def test_bare_number_is_an_item(self):
        assert parse_ref("4") == EntityRef(EntityTable.ITEM, 4)

    def test_bare_number_with_surrounding_whitespace(self):
        assert parse_ref("  12 ") == EntityRef(EntityTable.ITEM, 12)

    @pytest.mark.parametrize(
        "text,table",
        [
            ("G2", EntityTable.GOAL),
            ("g2", EntityTable.GOAL),
            ("H3", EntityTable.HABIT),
            ("h3", EntityTable.HABIT),
            ("A5", EntityTable.ALLOWANCE),
            ("a5", EntityTable.ALLOWANCE),
            ("E19", EntityTable.ENTRY),
            ("e19", EntityTable.ENTRY),
        ],
    )
    def test_prefixes_resolve_case_insensitively(self, text: str, table: EntityTable):
        ref = parse_ref(text)
        assert ref.table is table
        assert ref.id == int(text[1:])

    def test_unknown_prefix_is_refused_not_guessed(self):
        with pytest.raises(ValueError, match="unknown"):
            parse_ref("X9")

    def test_empty_string_is_refused(self):
        with pytest.raises(ValueError):
            parse_ref("")

    def test_prefix_with_no_digits_is_refused(self):
        with pytest.raises(ValueError):
            parse_ref("H")

    def test_garbage_is_refused(self):
        with pytest.raises(ValueError):
            parse_ref("done")

    def test_negative_number_is_refused(self):
        with pytest.raises(ValueError):
            parse_ref("-4")
