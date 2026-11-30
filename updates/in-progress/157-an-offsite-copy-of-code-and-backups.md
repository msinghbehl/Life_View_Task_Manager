# 157 — An offsite copy of the code and the nightly backups

Status: in progress (2026-11-29)
Raised by: the orchestrator's backlog triage, 2026-11-14, agreed by the user

## Why

Everything lives on one MacBook:

- the code: GitHub `origin/main` was last pushed 2026-08-16 and is 279
  commits behind (as of 2026-11-28); pushing is blocked by
  [121](121-design-publishing-this-repo-safely.md) (31 private names in
  commit messages);
- the live database, `~/LifeView/data/lifeview.db`;
- every backup, `~/LifeView-backups/` (nightly `lifeview-daily-*.db` at
  03:00 and every `pre-ship-*` snapshot).

One lost or dead laptop loses the code, the data and the backups together.

## Decided with the user, 2026-11-29

- **Code only.** The database and its backups stay on this Mac. The user
  chose this knowingly: losing the laptop still loses the data, and only the
  code is protected. (iCloud for the DB stays a possible later ticket.)
- **A new PRIVATE GitHub repo**, separate from `origin`, which is PUBLIC and
  stays untouched under [121](121-design-publishing-this-repo-safely.md).
- **The full history, scrubbed.** Not snapshots: the user chose to keep
  history offsite. Measured on 2026-11-29 against `main`: **187** historical
  text blobs across 127 paths hold **50** distinct private names, and commit
  messages hold **31** (32 case-insensitive). The working tree holds 0.
- **Updated on every ship.** `scripts/deploy.sh ship` pushes after its smoke
  test passes: what is live is what is backed up.

# Implementation spec

## Decisions

- **D1. Never rewrite the real repo.** `scripts/offsite.sh` mirror-clones
  local `main` (only `main`; no other branch, no tag, since tag messages are
  unscanned text) into a fresh temp directory, rewrites **that** copy, and
  deletes it afterwards. The checkout's own refs, objects and history are
  untouched; prove it in a test (refs and `git rev-parse main` identical
  before and after).
- **D2. The scrub.** `git filter-repo` on the copy, with `--replace-message`
  and `--replace-text` generated at run time from
  `privacy_scan.private_names()` (the live DB, read-only, the same set and
  `ALWAYS_FINE` exceptions the scan uses), each name → a fixed placeholder
  (e.g. `[private]`), matched **case-insensitively**. The name list is never
  written to a tracked file or left on disk after the run. `git-filter-repo`
  becomes a dev dependency installed into `.venv` (say how in
  `docs/provisioning-guide-mac.md`); it is never needed by `api.py`/`bot.py`.
- **D3. The tip must be the real code.** The rewritten tip's tree must be
  byte-identical to local `main`'s tree. If a case-insensitive match would
  change the current tree (a generic word that happens to equal a name),
  refuse and list the **paths** only (never the names) so the user can
  decide `ALWAYS_FINE`; never silently push altered code.
- **D4. Verify the whole rewritten history before any push; refuse on any
  hit.** Over **every** commit message and **every** blob reachable from the
  rewritten `main` (text suffixes as the scan, case-insensitive): zero
  private names. Plus a generic secrets/PII pass over the same history:
  emails other than `noreply@`, Telegram bot tokens, `sk-`/`sk-or-` keys,
  tailnet `*.ts.net` hostnames other than the documented placeholders, and
  any path ever committed matching `*.db`, `*.sqlite*`, `.env`. A hit prints
  counts and paths, never the matched text, and pushes nothing.
- **D5. Only to a private remote, never `origin`.** The remote comes from
  `LV_OFFSITE_REMOTE` in `.env`-free config (e.g. `git config
  lifeview.offsite`), set by the user. Before pushing, refuse if it equals
  `origin`'s URL, or if `gh repo view <it> --json isPrivate` is not `true`
  (no `gh`/no network → refuse, don't guess). Push is `--force-with-lease`
  of `main` only: a new name in the DB re-scrubs an old message, so hashes
  can change; that is expected for a backup and only ever touches this
  remote.
- **D6. Wired into ship.** After `run_smoke` passes, `cmd_ship` runs
  `scripts/offsite.sh`. A backup failure does not undo the ship and is not
  silent: it prints `shipped <sha>, but the OFFSITE COPY FAILED: <reason>` and
  ship exits non-zero. `LV_OFFSITE=0` skips it (tests, and a ship with no
  remote configured yet says plainly that it skipped). `doctor` reports the
  remote, its privacy, and the last pushed sha vs `main`.
- **D7. One rehearsed restore.** A test clones the rewritten copy (from a
  local bare stand-in remote) and shows its tip tree equals `main`'s and its
  `git log` count equals `main`'s.

## Tests

- Against a scratch repo with a fixture DB of fake names planted in old
  blobs, old messages and a tag: the pushed history (to a local bare
  remote) holds none of them; the tag is not pushed; the real scratch repo
  is unchanged (D1); the tip tree equals the original (D3).
- D3 refusal: a fake name that also appears in the current tree → refused,
  paths listed, nothing pushed.
- D4: each secret class planted in history → refused.
- D5: remote == origin → refused; `isPrivate` false or `gh` failing →
  refused (stub `gh`).
- D6: smoke fails → no offsite; offsite fails → the message and non-zero
  exit, ship not undone; `LV_OFFSITE=0` → skipped and said.
- **Mutation proofs:** case-sensitive matching (a lower-cased planted name
  must then leak and a test catch it); scanning the tree only instead of
  history; dropping the `isPrivate` check; pushing tags.
- **A real dry run, no push:** run the rewrite + D4 verify against the real
  `main` and the live DB (read-only), report counts before/after (expect
  187/50/32 → 0), and stop before pushing. The first real push is the
  user's, on their next ship, after the orchestrator creates the private
  repo with the user's go-ahead.

## Out of scope

- Publishing the repo (121); changing `origin` in any way.
- The database or its backups leaving this Mac.
