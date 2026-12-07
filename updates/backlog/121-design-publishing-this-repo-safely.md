# 121 — Design: publishing this repo safely

Status: **needs-decision** — ⚠️ **do not push until this is worked through**
Raised by: the user, 2026-10-11, immediately after
[120](../shipped/120-a-public-repo-with-none-of-my-data.md)

> *"Let's leave the push for later and create a ticket for when we do
> plan to push for what we learned from this exercise and things we
> should be cautious of, and also a reminder to do a proper grilling
> session on pushing before actually pushing."*

## ⚠️ Start here: run the grilling session FIRST

Before any `git push`, run the `grilling` skill against the push plan.
Not after drafting it — *as* the way of drafting it.

This is not ceremony. Ticket 120 was a careful, deliberate scrub that
still shipped **four distinct misses**, every one of them found by a
tool rather than by the person doing the work. A push is irreversible in
the way that matters: once a public clone exists, rewriting history
fixes your copy and nobody else's. The asymmetry between "ten minutes of
being interrogated" and "permanently public" is not close.

The question to be grilled on is **not** *"is the working tree clean?"*
— 120 settled that. It is:

- what is in the **history** that is not in the working tree?
- what is in the **commit messages**?
- what does the **combination** of innocuous facts reveal?
- what happens to the already-published commit from 2026-08-17?

## The state as of 2026-10-11

```
repo          github.com/msinghbehl/… — PUBLIC
last push     2026-08-17
unpushed      159 commits
already out   one generic domain word, in a design doc. Nothing else.
rollback tag  pre-merge-main-20261011
```

Working tree: `scripts/privacy_scan.py` reports clean over 716 files.

⚠️ **History: 31 private names remain in unpushed commit messages.**
Editing files does not touch them. Only rewriting history does.

⚠️ **`scripts/check.sh` no longer reports them** (ticket 156 D4). Its privacy
step scans commit messages only for what is not yet on the local `main`, so
that a clean piece of work can pass. The push grilling must therefore run
`python scripts/privacy_scan.py --upstream origin/main` itself, and treat a
non-empty result as blocking.

## What this exercise actually taught

### 1. The data was never the leak

Habits, Allowances, Goals and Foods live in `lifeview.db`, gitignored
since the first commit. The instinct to "stop tracking my data" was
aimed at a problem that did not exist. What leaked was their **names**,
typed by hand into fixtures, migration comments and the classifier
prompt — because concrete examples make reasoning sharper, and every one
of those examples was real.

**A `.gitignore` cannot defend against this.** The only defence is
reading the real names back out of the private store and grepping.

### 2. A hand-written denylist is always incomplete

The scrub map was built from `habit`, `allowance` and `food` — and
silently omitted `goal`, which holds the most sensitive rows in the
database. Nothing surfaced the omission; the map simply did not mention
a table, and a list cannot report what it was never asked about.

⚠️ **Enumerate from the schema, never from memory.** `privacy_scan.py`
reads every table, which is why it caught this on its first run.

### 3. A replacement that contains its original is not a replacement

Done twice in one sitting, ten minutes apart — a food mapped to itself
plus a trailing space, then a goal mapped to itself with a suffix
appended. Both looked like progress and changed nothing.

⚠️ Assert `old not in new` before writing. Obvious in hindsight, invisible
while typing.

### 4. Documenting a secret can copy it

The write-up for 120 quoted the sensitive goal names as *examples of what
had been scrubbed* — and the scanner flagged the ticket itself. Describe
the shape, never the value.

### 5. A guard that checks one surface gives a false all-clear

`privacy_scan.py` v1 scanned tracked files and reported "no private names
found" while 31 sat in commit messages. **A guard that is believed and
wrong is worse than no guard.** It now reports both, separately, because
the two need completely different remedies.

## Things to be cautious of, specifically

⚠️ **Commit messages.** They quote the user verbatim across ~159
commits, including the reports that opened each bug. A file scrub does
nothing to them.

⚠️ **Combination.** Each surviving detail is individually bland — a
timezone, a tailnet hostname, an employer-shaped word in a test, the
shape of a daily routine. Published together with a dated commit history
they describe a person's days quite precisely. Grill this specifically:
no single item will look like it matters.

⚠️ **The two already-public commits** predate all of this and were never
audited against the current rules. Check them rather than assuming.

⚠️ **`updates/` and `docs/adr/`** quote the user directly and at length.
That prose is the project's best asset and its biggest surface — the
reasoning is worth publishing, the quoted specifics may not be.

⚠️ **`web/tests/e2e/*-snapshots/*.png`** are rendered screenshots of the
UI. They were generated from fixtures, not live data — **verify that**,
do not assume it.

⚠️ **Rewriting history breaks the rollback tag.** `pre-merge-main-20261011`
points into the old history; re-tag afterwards or keep a full clone of
the pre-rewrite repo until the push is confirmed good.

## The decision to take, not taken here

How to deal with the 159 unpushed commits. Both are irreversible-ish and
neither is obviously right:

| | keeps | loses |
|---|---|---|
| **Squash to one commit** | simple, certain, no tooling | the entire development narrative, which is much of this project's value |
| **`git filter-repo`** | the narrative, ticket by ticket | needs a correct replacement list — and 120 just demonstrated how a hand-written one goes wrong |

⚠️ A third option worth grilling: publish a **curated** repo rather than
this one — the code and ADRs, with history starting at the push. Nothing
says the public artifact must be this working repo.

## Definition of done

- [ ] `grilling` session run against the push plan, before any push
- [ ] `python3 scripts/privacy_scan.py` clean on **files and messages**
- [ ] already-published commits audited under the current rules
- [ ] e2e snapshot PNGs confirmed fixture-generated
- [ ] a full clone kept until the push is confirmed good
- [ ] history decision made and written down *in this ticket* first

## Added 2026-10-25 — the scan cannot see untracked files

`scripts/privacy_scan.py` reads `git ls-files`, so a file that has not
been committed yet is invisible to it, and mid-work it reports "scanned
N tracked files" with no finding while new files sit unscanned. At push
time everything is committed, so the pre-push run is not fooled — but any
earlier "is this clean?" check is. Either scan `git ls-files --others
--exclude-standard` too, or print the untracked count so a clean result
cannot be mistaken for full coverage.

