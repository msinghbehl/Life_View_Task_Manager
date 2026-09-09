# Foods

The table behind *"I ate two eggs"*. Each food stores calories and
protein **per portion**; the bot multiplies by how many you had.

> Read [README.md](README.md) first if you have not — it explains
> soft-delete, versioning, and why some edits are refused.

**You usually do not need this tool.** The bot learns a food the first
time you eat it: it looks the nutrition up, shows you the numbers, and
remembers it once you tap ✅. This is for the rest — correcting a wrong
number, adding foods before you eat them, and bulk edits.

```bash
python scripts/foods.py list
```

```
   id  name                                 portion            cal  protein  aliases
    1  Bread                                1 slice            120      5 g  toast,slice of bread
    2  Egg                                  1 egg (50g)         70      6 g  eggs,boiled egg,scrambled egg
   12  Banana                               1 medium           121   1.48 g  bananas

  13 foods
```

## Add one

```bash
python scripts/foods.py add "Peanut Butter" "2 tbsp" --cal 190 --protein 7.5 \
    --alias "pb,peanut butter"
```

```
  added #14  Peanut Butter (2 tbsp)  190 cal, 7.5 g
```

The **portion** is the unit you will speak in. `"2 tbsp"` means saying
*"two peanut butters"* logs 2 × 190 cal — so make the portion match how
you actually eat it, not how the label is printed.

**Aliases are what save you later.** The bot matches on them, so include
the words you would actually say, misspellings included. If you
consistently mistype a brand name, make the misspelling an alias too —
it is what you will actually type, and dropping it costs a match on every
future capture.

## Correct a number

```bash
python scripts/foods.py edit 12 --cal 105
```

```
  #12 Banana: 121 -> 105 cal, 1.48 -> 1.48 g
  (past Entries are unchanged -- they stored their own resolved amounts)
```

That last line is the important one. An Entry stores the amount resolved
**when you logged it**, never a pointer to this table, so fixing a number
here changes what future captures compute and leaves your history alone.
A typo fix cannot restate what you ate last week.

`--protein` and `--portion` work the same way.

## Fix a name the bot does not recognise

This is the one that bites in practice. The bot matches on **aliases**,
so a food it cannot name is a food it will not find:

```bash
python scripts/foods.py edit 10 --alias "msft chicken,microsoft chicken,microsoft grilled chicken,work chicken"
```

⚠️ `--alias` **replaces the whole list**, it does not append. Run
`list` first and paste the existing aliases back in alongside the new
one, or you will silently drop the ones that already worked.

Editing an alias is safe and changes no history: an Entry stores the
amount resolved **when you logged it**, never a pointer to this table.

The bot is also given this list — **names and aliases, never the
numbers** — so it can name a food exactly instead of guessing at it. That
is why an alias you add here starts working immediately, with no restart.

⚠️ **Keep aliases specific.** A generic one on an older food quietly
steals every later, more specific food — `chicken breast` on food #7
catches anything mentioning a chicken breast, so a message meaning food
#10 lands on #7 instead. When two foods both match and neither matches
exactly, the bot now **asks** rather than guessing; before it silently
took the lowest id, which is how two servings got logged at 110 cal
instead of 190.

## See what was actually logged

`Today` has a **Nutrition logged today** section — one row per food, with
how many you had and the calories and protein that produced. It is the
fastest way to spot a food that resolved to the wrong entry, which a
gauge total can never show you:

```
NUTRITION LOGGED TODAY            1,282 cal · 107 g
  Banana                     2×    242 cal ·   2 g
  MSFT Grilled Chicken       2×    380 cal ·  56 g
```

## Retire one

```bash
python scripts/foods.py rm 14
```

```
  retired #14 Peanut Butter (soft-deleted; the row is still there)
```

Soft-delete, as everywhere ([LVTM-0002](../adr/0002-stable-ids-and-soft-delete.md)).
The row survives, so a raw `SELECT` still shows it — that is the design.

## Bulk edits, in a spreadsheet

This is the one to reach for when adding many at once.

```bash
python scripts/foods.py export ~/foods.csv
```

Open `~/foods.csv` in Numbers or Excel, change whatever you like, then:

```bash
python scripts/foods.py import ~/foods.csv
```

```
  1 added, 14 updated (nothing deleted -- use `rm` for that)
```

- A row **with** an `id` updates that food.
- A row **without** one creates a food — leave `id` blank to add.
- ⚠️ A row you **delete from the file is left alone, not deleted.** An
  accidental truncation in a spreadsheet must not silently wipe your
  table. Use `rm` when you mean it.

## Why protein is in grams but stored as milligrams

You type grams. `--protein 1.48` is accepted and meaningful.

Internally it is 1480 mg, and that precision matters: per-portion protein
is multiplied by how many you ate and rounded **once, at the end**. Store
a banana pre-rounded to 1 g and three of them read 3 g instead of 4, and
the error compounds on every multi-item meal.

Calories are whole numbers, so they need no equivalent.

## When something is refused

```bash
python scripts/foods.py edit 999 --cal 10
```

```
  refused: food id=999 does not exist
```

Refusals print as a readable line and exit non-zero — never a traceback.

## Checking a change before you make it

```bash
sqlite3 lifeview.db "VACUUM INTO '/tmp/rehearse.db'"
python scripts/foods.py --db /tmp/rehearse.db import ~/foods.csv
```

Use `VACUUM INTO` rather than `cp` — the database is in WAL mode and `cp`
would give you a stale copy.
