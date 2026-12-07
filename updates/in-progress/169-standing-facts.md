# 169 — Standing facts: what the agent remembers, only on your ✅

Status: ready-for-agent (after 168 merges)
Batch: goal-shaping agent, slice 4 of [165](165-the-goal-shaping-agent.md).
Builds on 166–168. Term: **Standing fact** in `CONTEXT.md`.

## Why

The agent runs in your own chat client, whose memory Life View cannot audit.
What it should carry between conversations — "prefers the bike to running",
"budget is tight until March" — lives in Life View as **Standing facts**, each
with the date you said it and the quote it came from. Only a Change set line
adds or retires one, so the model's reading of a passing remark never becomes
a fact about you without your ✅. A later line may cite a fact as its reason,
and its age shows.

# Implementation spec

## Decisions

- **D1. Migration `0048_standing_fact.sql`** (append-only once shipped):
  - `standing_fact(id, statement TEXT NOT NULL, quote TEXT NOT NULL,
    said_on TEXT NOT NULL (ISO date), added_by_line_id INTEGER NULL
    REFERENCES change_set_line(id), retired_at TEXT NULL, retired_by_line_id
    INTEGER NULL REFERENCES change_set_line(id))`, plus `standing_fact_live`
    view (`retired_at IS NULL`).
  - `ALTER TABLE change_set_line ADD COLUMN reason_fact_id INTEGER NULL
    REFERENCES standing_fact(id)`.
- **D2. Core — `core/standing_facts.py`**: `add_fact(conn, statement, quote,
  said_on, line_id) -> int`, `retire_fact(conn, fact_id, line_id)` (refuses an
  already-retired or unknown fact), `live_facts(conn)`, `get_fact(conn, id)`.
  Writers commit, like every core writer.
- **D3. Two line kinds** in `core/change_sets/lines.py`:
  - `standing_fact_add {statement, quote, said_on}`: `statement` is the fact
    in the agent's words, `quote` is **your words** verbatim, `said_on` an ISO
    date not after `today`. Its `reason_source` must be `chat` (refused
    otherwise: a fact about you can only come from you). Creates; may be
    referenced by `{"line": N}`.
  - `standing_fact_retire {fact_id}` (a reference allowed). Refused if the
    fact is not live.
  These writers stamp the `change_set_line` id that added or retired the
  fact, but the dry run has no stored line yet. So in D1 `added_by_line_id`
  is **nullable**; `add_fact`/`retire_fact` take `line_id: int | None` and
  `apply_line` passes the stored line's id on the live apply and `None` on
  the dry run's copy. A test asserts every live `standing_fact` row has a
  non-null `added_by_line_id`.
- **D4. Citing a fact.** `ProposedLine` gains optional `reason_fact_id`.
  `reason_source = "standing_fact"` **requires** a live `reason_fact_id`;
  any other source **forbids** one. Stored in `change_set_line.reason_fact_id`.
  A fact retired after proposing makes approval refuse that line ("cites a
  retired fact"), checked in 166 D8 step 1 — and the fingerprint (167 D2)
  is unaffected, since the check refuses before applying.
- **D5. Impacts.** `standing_fact_add`: `Remember: "prefers the bike to
  running" — you said (2026-12-06): "I hate running, keep cardio on the bike".`
  `standing_fact_retire`: `Forget: "…" (remembered since 2026-12-06).`
- **D6. Reads.** `GET /change-sets/context` gains `standing_facts: [{id,
  statement, quote, said_on}]` (live only). `GET /change-sets/pending` lines
  gain `cited_fact: {id, statement, quote, said_on} | null`. `POST
  /change-sets` lines accept `reason_fact_id`. `GET /change-sets/kinds`
  picks the two kinds up automatically (168 D5).
- **D7. MCP.** `propose_change_set`'s line schema documents `reason_fact_id`.
  `instructions.md` adds: remember something only by proposing
  `standing_fact_add` with the user's verbatim quote; cite a fact with
  `reason_source: "standing_fact"` and its id; when a fact looks stale, ask,
  and propose `standing_fact_retire` if the user agrees.
- **D8. Web.** On `/changes`, a line citing a fact shows the tag
  `standing fact · Dec 6` with the quote beneath the reason. A collapsed
  **Remembered** section at the bottom of `/changes` lists live facts
  (statement, quote, date) read-only — retiring is a Change set line, never a
  button here.

## Tests

- pytest: add/retire through a Change set end to end; `standing_fact_add` with
  `reason_source` ≠ `chat` refused; future `said_on` refused; retire of a
  retired fact refused; citing requires a live fact and is forbidden for
  other sources; a fact retired between propose and approve → `Refused`
  naming the line; the dry run writes no `standing_fact` row to live; impact
  texts literal; context and pending payloads carry the new fields; every
  live fact row has `added_by_line_id`.
- MCP: the propose tool passes `reason_fact_id` through.
- Playwright: a cited fact's tag and quote render; the Remembered section
  lists facts; visual snapshot updated deliberately for `/changes` only.

**Mutation proofs:** allow `standing_fact_add` from `reason_source: "log"`;
skip the retired-fact check at approval; the live apply passes `line_id=None`
(the non-null `added_by_line_id` test fails); drop `reason_fact_id` from the pending payload.

Gate: `scripts/verify-all` green.

## Out of scope

Editing a fact's text (retire and add); facts outside Change sets; Re-shape (5).

## Comments

**2026-12-07 — accepted by the orchestrator at `894924d`.** Implementer's
`verify-all` PASS 52 rows (`.verify-runs/verify-all-2026-12-07T09-42-51Z.txt`).
Re-verified: full pytest `4971 passed, 19 skipped`, ruff clean; the
retired-fact mutant re-run by hand (red), restored green.

Departures accepted: a read-only `GET /change-sets/standing-facts` for the
web's Remembered section; reference helpers moved to `references.py` to keep
`lines.py` under 300 lines; the 167 journey now remembers a fact the real way
before citing it; blank statements/quotes refused.
