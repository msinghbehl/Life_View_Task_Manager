# 154 — Exercise search matches words, not one exact run of letters

Status: backlog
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
