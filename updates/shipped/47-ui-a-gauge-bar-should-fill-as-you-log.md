# 47 — UI: a gauge bar reads backwards; it should fill as you log

Status: ready-for-agent
Severity: medium — it is the first thing on `Today` and it reads as the
opposite of the truth
Reported by: the user, first day of real use

## The problem

`web/src/lib/types.ts`:

```ts
export const remainingFillFraction = (item) =>
  item.bound > 0 ? item.remaining / item.bound : 0;
```

So an untouched 2500-calorie Cap renders **100% full**, and the bar
*empties* as you eat. The user's words: *"it feels like it's showing I
have consumed 2300 calories"*.

Exactly backwards. A progress bar that starts full and drains is read by
almost everyone as a quantity that starts at zero and grows.

The existing docstring shows the reasoning that got here — it was fixing
a *different* bug (a fixed half-full guess when `pace` was null) and
chose the denominator that made an untouched gauge look "complete". That
solved the fallback and introduced this.

## D1 — the bar shows what you have done, in both directions

Fill = **what you have logged**, not what is left:

```
fill = 1 − remaining / bound          (clamped to [0, 1])
```

⚠️ This is the same formula for a Cap **and** a Floor, which is worth
stating because it looks like it should not be. `remaining` means "left
before the ceiling" for a Cap and "left before the minimum" for a Floor,
so `bound − remaining` is "consumed" in one and "contributed" in the
other — in both cases, *the thing you did*. One formula, no branch.

Rename it to `loggedFillFraction` so the next reader cannot mistake
which end it measures from.

## D2 — the two directions differ in what a full bar *means*

That is where Cap and Floor genuinely diverge, and it is a colour
decision, not a geometry one:

- **Cap** — filling is a warning. Neutral `--fill` while under, `--bad`
  once at or over the bound. (`--bad` on breach already exists; keep it.)
- **Floor** — filling is progress. Neutral `--fill` while under, and
  `--good` once the bar is full, because reaching a Floor *is*
  [LVTM-0028](../../docs/adr/0028-the-visual-language-is-sodium-instrument-light-first.md)'s
  "empty-and-complete win".

⚠️ `--good` is reserved by that ADR and must not be spent on anything
weaker than an actual win. A met Floor qualifies; a Cap merely
under-budget does not, and must stay neutral — a green bar for "you have
not eaten too much yet" would cheapen the token everywhere it is used.

Pass `direction` into `GaugeRow` and put the branch in CSS
(`[data-direction='floor'][data-state='met']`), not in the component's
logic.

## D3 — the number does not change

The row still prints `remaining`. "1 200 left" is the useful figure for
a Cap and "40 g to go" for a Floor, and both stay true when the bar
means the opposite thing. Only the bar is inverted.

## Tests

1. **The formula.** `loggedFillFraction` for an untouched Allowance is
   **0**, for a half-used one **0.5**, for a fully-used one **1**.
   ⚠️ The untouched case is the reported bug; it currently returns 1.
2. **Over-budget clamps to 1** (a Cap can go negative on `remaining`).
3. **`bound === 0`** does not divide by zero.
4. **A met Floor carries the `met` state** and an under-budget Cap does
   **not** — the assertion that stops `--good` leaking onto Caps.
5. A **visual regression** pass on the existing snapshots; they will all
   change and must be re-approved deliberately rather than auto-accepted.

## Out of scope

- The `pace` marker (`<b>`), which is a separate line and unaffected.
- Any change to `remaining` itself or to the API. This is presentation
  only; `core` is untouched.

---

# Shipped — 2026-09-07

Formula verified across every case, including the reported one:

```
untouched cap (the reported bug)   -> 0    (was 1)
half consumed                      -> 0.5
fully consumed                     -> 1
over budget (negative remaining)   -> 1
floor untouched                    -> 0
floor met                          -> 1
bound zero                         -> 0
```

Colour semantics verified against the **shipped CSS** by forcing each
state on a real row and reading the computed colour, rather than
asserting what the stylesheet was assumed to say:

```
cap   / ok      rgb(168, 95, 0)   --fill
cap   / breach  rgb(196, 31, 44)  --bad
floor / ok      rgb(168, 95, 0)   --fill
floor / met     rgb(18, 128, 90)  --good
cap   / met     rgb(168, 95, 0)   --fill   <- no --good leak onto a Cap
```

That last row is the one worth keeping: it proves the `data-direction`
scoping holds, so a Cap can never render the win colour.

## Also fixed here, found in the screenshot

`Today`'s alert zone read **"N Unclassified — held after the classifier
failed"**. Since [41](../shipped/41-improvement-a-stated-non-event-is-held-as-unclassified.md)
that queue also holds messages the classifier *understood* — a stated
non-event, or a capture it wrongly returned empty for — so calling them
a failure tells the user something untrue about their own message. Now
reads "N Held — nothing was logged for these". The Inbox's own
empty-state carried the same claim and was corrected to match.
