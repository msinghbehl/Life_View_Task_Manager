# 157 — An offsite copy of the code and the nightly backups

Status: needs-decision (where the copy lives)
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

## The decision needed first

Where the copy lives, with these constraints:

- The **code** copy must not be public, so it sidesteps 121 entirely: a
  private remote, or a `git bundle` written next to the database copy.
- The **database** holds private names (habits, foods). It must go somewhere
  only the user can read, and should be encrypted at rest if it leaves
  Apple's own storage.
- No new always-on service and no new paid dependency without the user
  saying so (CLAUDE.md: minimal dependencies). A launchd job like the
  existing `com.lifeview.backup` is the natural shape, installed by
  `deploy.sh` (never by an agent).

Candidates to grill: an iCloud Drive folder (already on this Mac,
encrypted by Apple), an external drive, a private GitHub repo for the code
plus iCloud for the database.

## Out of scope

- Publishing the repo (121).
- Restoring from the copy, beyond one rehearsed restore that proves the copy
  opens (`PRAGMA integrity_check`, schema version).
