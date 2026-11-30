"""Exercise name search by words (ticket 154).

`GET /exercises?q=` used to keep a row only if the whole query was one
substring of the name, so "inclined dumbbell press" found nothing though
"Incline Dumbbell Press" exists. Gym words come in any order, with
plurals, hyphens and abbreviations, so a query is a bag of words here.

Pure: rows in, ranked rows out. No ranking is stored; it is recomputed on
every read (LVTM-0006).
"""
from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import TypeVar

Row = TypeVar("Row", bound=Mapping)

_WORD = re.compile(r"[^\W_]+")
_ABBREVIATIONS = {"db": "dumbbell", "bb": "barbell", "kb": "kettlebell"}
_MIN_QUERY_WORD = 2
_MIN_PREFIX = 3


def _words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def _query_words(q: str) -> list[str]:
    """Expanded, de-duplicated (first occurrence wins), short words dropped."""
    words = [_ABBREVIATIONS.get(w, w) for w in _words(q) if len(w) >= _MIN_QUERY_WORD]
    return list(dict.fromkeys(words))


def _plural_of(query_word: str, name_word: str) -> bool:
    """A query word is the name word plus an `s` ("ups" for `up`), which the
    3-character prefix floor would otherwise never reach (ticket 158 D3).
    Query side only, like the abbreviations; `ss` ("press") is not a plural."""
    return (
        len(query_word) >= _MIN_PREFIX
        and query_word.endswith("s")
        and not query_word.endswith("ss")
        and query_word[:-1] == name_word
    )


def _matches(query_word: str, name_word: str) -> bool:
    if query_word == name_word or _plural_of(query_word, name_word):
        return True
    if min(len(query_word), len(name_word)) < _MIN_PREFIX:
        return False
    return name_word.startswith(query_word) or query_word.startswith(name_word)


def rank(rows: Sequence[Row], q: str) -> list[Row]:
    """Rows whose name shares at least one word with `q`, best first.

    Best is: most query words matched, then fewest name words left over
    (the shorter, closer name), then name. A query with no usable word
    filters nothing and keeps the caller's order."""
    query = _query_words(q)
    if not query:
        return list(rows)

    scored: list[tuple[int, int, str, Row]] = []
    for row in rows:
        name_words = _words(row["name"])
        matched = sum(any(_matches(qw, nw) for nw in name_words) for qw in query)
        if matched == 0:
            continue
        unmatched = sum(not any(_matches(qw, nw) for qw in query) for nw in name_words)
        scored.append((-matched, unmatched, row["name"].lower(), row))
    scored.sort(key=lambda item: item[:3])
    return [item[3] for item in scored]
