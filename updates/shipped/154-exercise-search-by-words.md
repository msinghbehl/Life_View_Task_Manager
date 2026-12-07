# 154 — Exercise search matches words, not one exact run of letters

Status: shipped
Batch: third gym feedback (152–155), 2026-11-14
Found by: the user, 2026-11-14 ("couldn't find inclined dumbbell bench press
so went with dumbbell bench press instead")

## Why

`GET /exercises?q=` (`api_routes/training_exercises.py`) keeps a row iff the
whole lower-cased query is a substring of the name. "incline dumbbell bench
press" and "inclined dumbbell press" both find nothing, though **Incline
Dumbbell Press** (live id 235) exists. Gym words come in any order, with
plurals, hyphens and "DB".

# Implementation spec

## Decisions

- **D1. A pure function in core**, `core/training/exercise_search.py`
  (`rank(rows, q) -> list[row]`), called by the route. The route's docstring
  ("no domain rule here to own") gets updated; this is now real logic and
  must be unit-testable.
- **D2. Words.** Lower-case both sides and split on anything that is not a
  letter or digit (so "Chin-Up" is `chin`, `up`). Expand a query word through
  a tiny fixed map: `db`→`dumbbell`, `bb`→`barbell`, `kb`→`kettlebell`.
  Drop query words shorter than 2 characters.
- **D3. A query word matches a name word** when one is a prefix of the other
  and the shorter is at least 3 characters, or they are equal. So
  `inclined`~`incline`, `dumb`~`dumbbell`, `presses`~`press`, `up`=`up`.
- **D4. Keep a row iff at least one query word matches.** Rank by: number of
  query words matched (desc), then number of name words left unmatched
  (asc; prefers the shorter, closer name), then name. `total` and
  `limit`/`offset` keep their meaning over the ranked list.
- **D5. Same route, same shape.** Every caller (150/152's picker, 153's) gets
  this for free. An empty or all-dropped query behaves as today (no `q`
  filter).

## Tests

- Unit tests over a fixture of real catalogue names (pull them from the
  seeded import the tests already use, not hand-typed). Acceptance:
  - "incline dumbbell bench press" → Incline Dumbbell Press in the top 3.
  - "inclined dumbbell press" → Incline Dumbbell Press first.
  - "db shoulder press" → Dumbbell Shoulder Press first.
  - "chin up" and "chinup"… at least "chin up" → Chin-Up first.
  - "seated cable row" → Seated Cable Rows first.
  - A nonsense query → empty, `total` 0.
- Route test: ranking order survives pagination (`offset`).
- **Mutation proofs**: revert to substring match; drop the prefix rule; drop
  the rank and sort by name only. Each must turn a test red.
- `verify-lifeview`: in `train-swap.mjs` (or a small new journey), type
  "inclined dumbbell press" and pick the first result.

## Out of scope

- Fuzzy spelling (edit distance), muscle-name search.

## Shipped

2026-11-14. `core/training/exercise_search.py` holds `rank(rows, q)`, a pure
function (D1). `GET /exercises?q=` calls it after the muscle/equipment filters,
so `total`, `limit` and `offset` count over the ranked list (D4, D5); the
route docstring is updated. No web change: the swap sheet already sends `q`.
One choice the spec left open: repeated query words (including `db dumbbell`
after expansion) count once.

Real-catalogue results (584 strength rows): "inclined dumbbell press" ->
Incline Dumbbell Press first; "db shoulder press" -> Dumbbell Shoulder Press;
"chin up" -> Chin-Up; "seated cable row" -> Seated Cable Rows; "incline
dumbbell bench press" -> Incline Dumbbell Press second, behind Dumbbell Bench
Press (all three query words vs. two, tie broken by name; inside the top 3).
"chinup" also finds Chin-Up first, because it is a prefix match on `chin`.

Tests: `tests/test_exercise_search.py` (19, real catalogue plus small lists) and
four new route tests in `tests/test_api_training_exercises.py`. `pytest -q`:
4340 passed, 1 xfailed (the known backfill-peaks finding). `ruff check .`
clean. `tsc -b` clean, `oxlint` one pre-existing warning (`Sheet.tsx`), the
swap and info-sheet Playwright specs 62 passed / 1 skipped. Journey
`train-swap.mjs` now types "inclined dumbbell press" and takes the first
result: PASS on iPhone 13 light and iPhone SE dark.

| Mutation | Red tests |
| --- | --- |
| Route back to whole-query substring | `test_list_exercises_q_matches_words_and_ranks_the_closest_name_first`, `..._ranking_order_survives_pagination`, `..._q_with_only_dropped_words_is_not_a_filter` |
| `_matches` is substring | `test_inclined_matches_incline_by_prefix`, `test_prefix_in_either_direction`, `test_a_prefix_shorter_than_three_characters_does_not_match`, `test_a_substring_that_is_not_a_prefix_does_not_match` |
| Drop the prefix rule | `test_inclined_matches_incline_by_prefix`, `test_a_plural_name_matches_a_singular_query`, `test_prefix_in_either_direction` |
| Sort by name only | 8 incl. `test_more_matched_query_words_rank_first`, `test_every_word_in_any_order_finds_the_exercise`, `test_ranking_order_survives_pagination` |
| Drop the unmatched-words tiebreak | `test_fewer_unmatched_name_words_break_the_tie`, `test_every_word_in_any_order_finds_the_exercise`, `test_db_expands_to_dumbbell` |
| 3-character prefix floor to 1 | `test_a_prefix_shorter_than_three_characters_does_not_match` |
| Drop the `db`/`bb`/`kb` map | `test_db_expands_to_dumbbell`, `test_expansion_map_covers_db_bb_kb`, `test_list_exercises_q_matches_words_and_ranks_the_closest_name_first` |
