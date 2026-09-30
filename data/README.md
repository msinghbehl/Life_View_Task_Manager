# Vendored reference data

## `exercises.json`

876 exercises from [`yuhonas/free-exercise-db`](https://github.com/yuhonas/free-exercise-db),
**Unlicense (public domain)**. Fetched 2026-09-27 from
`https://raw.githubusercontent.com/yuhonas/free-exercise-db/main/dist/exercises.json`.

Vendored rather than fetched at seed time so `scripts/exercises.py import` is
reproducible with no network and no dependency on GitHub staying up. 982 KB.

⚠️ **Only `category == "strength"` (584 of 876) is imported** — the rest are
stretching, plyometrics, strongman and olympic lifts, which
[LVTM-0035](../docs/adr/0035-the-volume-band-audits-the-program-it-never-generates-it.md)
keeps away from a Slot.

⚠️ **Real rows carry nulls**, and the schema must allow them or the import
silently drops usable exercises: of the 584 strength rows, 8 have no `force`,
6 no `equipment`, 4 no `mechanic`, 4 no `instructions` and 3 no `images`.

Images are **not** vendored (the upstream repo is ~97 MB of them); ticket 111
serves them from upstream raw URLs by relative path.
