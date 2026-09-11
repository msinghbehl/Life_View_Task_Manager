# 67 — A month calendar, leaner marks, and food estimates that are checked

Status: shipped 2026-09-10
Asked for by: the user

## 1 — the consistency panel is a real calendar

> *"almost like a calendar widget with full tracking... let's say it's Oct 20th, I should see a month view of Oct and a small back arrow opens September"*

[66](66-bug-the-consistency-heatmap-was-invisible.md) made the marks
visible and aligned the first one to its weekday, but the grid was still
a flat run of cells. Past a week it wrapped with no sense of *which*
week — you could see four marks and not know which Tuesday you missed.

`MonthCalendar` draws one month: correct leading blanks, every day
numbered, `‹ ›` to step months.

⚠️ **The calendar navigates independently of the page's window picker.**
They answer different questions — the picker scopes the XP figures ("how
much growth since when"), the calendar asks "what did that month look
like". Tying them together would mean the calendar could never show one
clean month, which is the thing being asked for.

⚠️ **Arrows are disabled, never hidden, at the ends.** A control that
vanishes reads as a rendering fault; a greyed one says *this is the
edge* — and the edge is real: nothing exists before the day the system
started ([LVTM-0016](../../docs/adr/0016-the-new-system-starts-empty.md)),
and a heatmap of the future is refused by the server.

⚠️ **A day with no row is drawn as a number, not a Mark.** It is outside
the tracked range, which is not the same as "nothing was due" — giving
it a Mark would invent a verdict for a day the system never judged.

Month arithmetic goes through `Date`, so December → January rolls the
year and February gets its leap day for free. Verified on both.

## 2 — leaner marks

`.mk--cell` drops from an 8px radius to 4px. A four-day strip could carry
chunky cells; a month is ~35 of them, and at that density the heavy
radius read as a wall rather than a calendar.

⚠️ **The six shapes are untouched.**
[LVTM-0022](../../docs/adr/0022-the-heatmap-is-the-economy-drawn.md)
encodes state by *shape*, never by hue or size, so slimming the cell must
not slim what distinguishes the states.

## 3 — food estimates are validated before they are offered

> *"I want a smarter agent to query for it and then also still do a validation since these numbers are important"*

The old check was only "not negative". A lookup could return anything
plausible-looking and it was written on a ✅.

**The validation is arithmetic and physics, never a second model call.**
It costs nothing, cannot itself hallucinate, and catches the failure that
matters — a confident wrong number written into a fold the user then
reads as fact.

The load-bearing rule: **protein carries 4 kcal/g, so a food cannot
contain more protein-energy than total energy.** 50 g of protein is 200
calories; it cannot live in a 100-calorie bar. A model inventing one
number rarely keeps the other consistent with it, so that single
constraint rejects most invented pairs.

⚠️ Tolerance of 1.15 is deliberate, and tested from both sides. A real
protein shake is 150 cal / 30 g — 120 calories of protein energy in a
150-calorie drink, which is tight but true. A check strict enough to
reject invented numbers must not reject the honest products it exists to
protect; a mutation tightening it to 0.5 fails two tests.

Also: a rejected answer is **re-asked with the reason attached** —
re-asking unchanged mostly re-earns the same answer. And an explicit
`{"unknown": true}` is not retried into a guess: an honest "I don't
know" becomes a Question the user can answer exactly.

Against the live model:

```
chipotle chicken burrito bowl   1 Chipotle chicken burrito bowl   645 cal  38 g
kirkland protein bar            1 Kirkland Protein Bar            200 cal  20 g
a handful of almonds            1 handful of almonds (23g)        160 cal   6 g
```

⚠️ Evidence, not a test. Nothing here asserts what the model returns —
the nine tests cover the validator and the retry, which are deterministic.

---

# Follow-up — the estimator was too cautious (same day)

> *"I tried half a plate butter chicken biriyani and it came back with 'I couldn't look it up'. I like your algorithm, I only say that we still have an intelligence layer on top of it too."*

⚠️ **The validation was not what refused it.** Reproduced first, and the
model never reached the validator:

```
'butter chicken biriyani'               -> {"unknown": true}
'half a plate butter chicken biriyani'  -> {"unknown": true}
'butter chicken biryani'                -> {"unknown": true}
```

The prompt was the problem, and it was mine. It said *"prefer the
manufacturer's label… close is fine, invented is not"* and then offered
an `unknown` escape. A home-style dish has no label and no standard
serving, so the model read "unrecognisable" and took the exit. I had
written a rule for packaged food and applied it to everything a person
actually eats.

## D1 — estimating is the job, not a fallback

The prompt now says so outright, and tells it **how**: decompose a
composite dish into components, size each for the stated portion, add
them up. Half a plate of biryani is a cup of basmati, a few ounces of
chicken thigh, and a cream-and-butter tomato sauce — each of those is a
number the model knows.

`unknown` is narrowed to *the text names no food at all*, with the normal
case named explicitly so it cannot be mistaken for the exception.

## D2 — one push-back before accepting a refusal

If it still answers `unknown`, it is re-asked once with the way out
spelled out. Something that genuinely is not food says `unknown` again
and becomes a Question — still the right answer, and better than a
fabricated number.

⚠️ A test previously asserted *"an explicit unknown must not be
re-asked"*. That test encoded the over-cautious behaviour and was
rewritten, not deleted — with the reason recorded, because the earlier
reasoning ("an honest I-don't-know is worth more than a guess") is right
in general and wrong when the refusal is reflex rather than honest.

## The validator is unchanged

Nothing was loosened. The physics check, the bounds and the informed
retry all stand — the estimate still has to be defensible, it just has to
be *attempted* first.

```
half a plate butter chicken biriyani   650 cal · 18 g
butter chicken biriyani (0.5)          820 cal · 28 g
rajma chawal                           420 cal · 12 g
two rotis with dal                     450 cal · 15 g
asdfgh                                 -> asks the user
```
