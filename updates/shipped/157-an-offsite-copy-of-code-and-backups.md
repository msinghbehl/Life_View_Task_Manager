# 157 — An offsite copy of the code and the nightly backups

Status: accepted 2026-11-30 (ff7ac9e, f91c879, f5167ce, 6198dc7, 620ad1a; verify-all PASS 44 at 620ad1a). First push waits on: merge to main, the private repo, the next ship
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

- **D8. Amendment, decided with the user 2026-11-29 after the first dry run
  refused.**
  1. **The 8 generic words go into `privacy_scan.ALWAYS_FINE`.** They are
     Coffee, Savings, Fluids, Dining out, Weigh in, Egg Whites, Brushing
     and ON Protein. The scrub leaves them alone, and that clears the path
     finding too (shipped ticket 96's filename).
  2. **The 8 personal names are reworded out of the current tree**, into
     neutral wording ("fruit", "a work latte", "first/second brushing", an
     invented brand), keeping each file's meaning and each test's
     assertion. The history scrub removes them from all history.
     ⚠️ **Found while doing it, a ninth class.** 6 more names, plus 2 of
     the 8 again, sat in the tree **split across a line wrap**, a quoted
     `> ` line or a `--`/`#` comment. Every matcher (the scrub, D4 and
     `privacy_scan`) read a name's words joined by one space, so all three
     were blind to these, and a push would have carried them while every
     gate said clean. They are reworded the same way. Every matcher now
     reads `privacy_scan.NAME_GAP` (spaces, or a line break and the next
     line's indent or quote or comment marks) between a name's words.
  3. **`privacy_scan.py` matches in any case**, names and `ALWAYS_FINE`
     alike, and across `NAME_GAP`. It shares one `fold()` with the offsite
     check. `check.sh` keeps `--upstream main` for messages.
  4. **D4 allowances, exact and narrow.** An email is allowed only inside a
     file named `package-lock.json`, the one lockfile in the history; its
     addresses are third-party package authors. The `*.ts.net` host
     `life-view.ts.net` is allowed as that exact string. It is a made-up
     placeholder, and the user's real tailnet name is different. Any other
     host, or an email anywhere else, is still refused.
  5. **Author and committer emails stay** in commit headers. It is the
     user's own private repo.
  6. **The `streaks-shields-linking` journey seeds its 4 frozen days inside
     today's Pacific month**, whatever today is (`frozenRanges` in
     `.claude/skills/verify-lifeview/scripts/month.mjs`). It used to seed
     today −2, −1, +1 and +2, so on a month's first two and last two days
     one day fell in the neighbouring month and "❄4" read "❄3".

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

# Implementation (2026-11-29)

`scripts/offsite.sh push | dry-run | status`, a wrapper over
`scripts/offsite.py` (the gates), `offsite_scrub.py` (the filter-repo child),
`offsite_verify.py` (D4) and `_offsite.py` (names, scrub regex, a `git` that
always sets its own `GIT_DIR`). `deploy.sh ship` runs `push` after the smoke
test, and `doctor` runs `status`. `git-filter-repo==2.47.0` is a dev
dependency.

Choices beyond the letter of D1 to D7, each one stricter:

- **The names never touch disk, not even a temp file.** Instead of
  `--replace-text`/`--replace-message` files, filter-repo runs as a library
  in its own process with blob and message callbacks. The names reach it as
  JSON on stdin. The child refuses unless `GIT_DIR` is a bare repo under the
  temp directory, and every `git` call strips an inherited `GIT_DIR`, so a
  ship run from a git hook cannot aim the rewrite at the checkout.
- **The scrub is Unicode-case-insensitive** (a `str` regex over
  surrogate-escaped bytes, so an untouched blob comes back byte-identical).
  It skips binary blobs, by filter-repo's own NUL rule. **The check is a second,
  independent opinion.** It uses an NFKC case-fold, reads every text blob
  whatever its suffix, reads binary blobs byte-wise, reads the whole raw
  commit object, and checks **every path ever committed**. The scrub cannot
  rewrite paths, so a name in a path is refused, never renamed.
- **Refusing is the default.** A database missing any `NAME_TABLES` table, an
  empty name list, or a name inside the placeholder each refuse. Remote
  privacy is `gh ... --jq .isPrivate` printing exactly `true`. The remote is
  read with `git config --local` only, so a test sandbox cannot see a global
  one. After the push, `ls-remote` must show exactly the verified sha.
  `--prune-empty never` keeps the commit count equal.
- **The last push is recorded** in `~/LifeView/offsite.last` (main sha,
  pushed sha, time) for `doctor`. It records an event, not a derived number.

## The real dry run, 2026-11-29: REFUSED, as designed

Against `main` (`9d3c3d8`, 287 commits, 3689 blobs) and the live database
(read-only):

| | before | after the scrub |
|---|---|---|
| blobs holding a name (case-folded, every text blob) | 330 across 156 paths, 50 names | 0 |
| the same, measured as this ticket did (case-sensitive, scan suffixes) | 187 across 127 paths, 50 names | 0 |
| commits holding a name | 35, 32 names | 0 |
| paths holding a name | 1 | 1 |
| secrets | email 1, tailnet host 1 | the same |
| commits | 287 | 287 |

**D3 refuses.** Case-insensitively, 16 of the names are ordinary words that
the current tree uses in another case, in 65 files. Every one is a
code/doc file about foods, goals or readings. The paths are in the run's
output. The user decides, per word, between `ALWAYS_FINE` and a rename.

**D4 refuses on three more findings:**
- the one path name, `updates/shipped/96-two-[private]s-keyed-to-the-dairy.md`.
  It is the same word class as D3, and the same decision clears it;
- an email in `web/package-lock.json`'s history, a third-party package
  author's address rather than the user's. The rule as written still refuses it;
- a `*.ts.net` host in `prototypes/21-empty-states-and-app-shell.html`. It is
  not one of the two documented placeholders.

Not scanned: the author and committer emails in commit headers. They are the
user's own identity on the user's own private repo.

## The dry run after D8, 2026-11-29: every gate passes once this branch is on `main`

The counts below are smaller than the first run's, because the 8 generic
words left the name list. Matching is now case-folded and reads across a
line wrap.

| | before the scrub | after |
|---|---|---|
| blobs holding a name | 145 across 89 paths, 43 names | 0 |
| commits holding a name | 25, 26 names | 0 |
| paths holding a name | 0 (ticket 96's filename is now a generic word) | 0 |
| secrets, forbidden paths | 0, 0 (the lockfile email and the placeholder host are allowed) | 0, 0 |

- **Against `main` as it is (`9d3c3d8`):** D4 finds 0 and D7 holds
  (287 = 287). D3 refuses on 23 files, exactly the files this branch
  rewords, because `main` does not have the rewording yet.
- **Against a throwaway clone whose `main` is this branch's tip:** D3
  passes (the tip tree is byte-identical), D7 holds (290 = 290), and D4
  finds 0. So the first real push passes once this branch is merged.
