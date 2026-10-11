# 120 — A public repo with none of my data in it

Status: **shipped**
Asked for by: the user, 2026-10-11

> *"Let's scrub pass and remove the names of my actual habits and
> allowances and change them to generic names. How do we remove my habit
> and allowances from being git tracked ... maybe we create a separation
> of things getting tracked locally but not on our github repo?"*

## ⚠️ The premise needed correcting first

**The habits and allowances were never git-tracked.** They live in
`lifeview.db`, gitignored since the first commit. The separation the user
was asking for already existed and was working:

```
tracked .db files   0
real .env           exists and IS gitignored  (.env.example is a template)
backups dir         not in the repo
```

What leaked was not data. It was **their names, typed by hand** into test
fixtures, migration comments and the classifier prompt — by me, over
dozens of tickets, because real examples make the reasoning concrete. No
`.gitignore` can catch that.

## And the repo is public

```
visibility   PUBLIC
last push    2026-08-17
unpushed     158 commits
```

Only one name was already published — `Calories`, in a backlog design
doc, which names a `Unit` rather than a person. Everything else sat in
the unpushed commits, which is the cheapest possible place for it: they
can be rewritten with no coordination cost at all.

## The scrub

419 replacements across 106 files, then 27 more over two correction
passes. Habits, allowances, goals and distinctive foods are now generic.

⚠️ **Common nouns were deliberately kept.** `Gym`, `Bath`, `cheese`,
`pizza`, `Bread`, `Calories`, `Protein`. Replacing those would mangle
English prose across dozens of ticket write-ups and protect nobody —
`Gym` is the universal example habit, and `Calories` names
`Unit.CALORIES`. The governing test is *"would this, alone, tell a
stranger something about the person?"*, never *"is it inconvenient to
rename?"*.

## The guard, which immediately earned its place

`scripts/privacy_scan.py` reads the names from the **gitignored
database** at runtime and greps every tracked file. It contains no
private names, which is the whole trick: the denylist cannot be
committed, because the denylist *is* the secret.

It found three things the hand-written map missed, on its very first run:

⚠️ **The `goal` table was never enumerated.** My map covered
habit/allowance/food and simply forgot goals — which are the most
sensitive rows in the whole database: target compensation, employer
level, performance-review score, the kind of job being looked for. Only
two reached the repo, and that was luck, not design. The scan reads
*every* table, which is why it caught what a hand-written list could
not.

⚠️ **And this write-up re-introduced six of them.** The first draft
quoted those goals verbatim as examples of what had been scrubbed, and
the scan flagged the ticket itself. Documentation of a secret that
quotes the secret is not documentation, it is a copy — describe the
shape, never the value.

⚠️ **A replacement that contained its own original.** One food name
was mapped to itself plus a trailing space, so it never left. **Then I
made the identical mistake again** one pass later, mapping a goal to
itself with ` (example)` appended. The scan failed both times; pass
three asserts `old not in new` before writing.

Two self-inflicted instances of one bug, in one sitting, both caught only
because the guard existed. That is the argument for the guard.

## Still to do before pushing

The names remain in the **158 unpushed commits**. Scrubbing the working
tree does not remove them from history, and `git log -p` would hand them
to anyone. Rewriting that history is a separate, deliberate act and is
NOT done here.

## Proof

```
privacy_scan   714 tracked files, no private names found
python        3871 passed
e2e            319 passed
```
