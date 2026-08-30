# 20 — The two Telegram message shapes

Status: shipped
Type: wayfinder:prototype
Assignee: wayfinder-session

Blocked by: [06-ui-mockups](../shipped/06-ui-mockups.md) ✅

## Question

⚠️ **These are not web screens, and they are the most-read surface in the
product** — the web UI needs Tailscale, the chat does not. They are still
designed artifacts and nothing about them is HTML, so
[LVTM-0028](../../docs/adr/0028-the-visual-language-is-sodium-instrument-light-first.md)
does **not** apply. What is designable is ordering, line shape and rhythm.

Mock the **Check-in** and the **Last Call**
([LVTM-0015](../../docs/adr/0015-a-push-is-a-question.md) — there are exactly
three push kinds, and a fact is never pushed).

### What has to be solved

- ⚠️ **The three-question cap is a layout constraint, not a suggestion.** The
  whole Check-in must be answerable on one phone screen. If the mockup needs
  scrolling to reach the buttons, the design is wrong, not the cap.
- How three stake-ranked questions, plus a `+N more →`, plus a quote, plus the
  day-ahead line read together without becoming a wall.
- **What a fact line looks like next to a question** — they are different
  objects and must not be answerable-looking when they are not.
- Ranking is [LVTM-0023](../../docs/adr/0023-stake-is-a-tier-not-a-magnitude.md)'s
  tier — **repair › prevent › exit** — so the *order* carries meaning and the
  design must not flatten it.

### The 1st-of-month Check-in is a different message

07 D6: it carries the monthly coaching note **in full** and drops that day's
quote. Prose where questions usually are, and the one Check-in most likely to
be read slowly. Draw it separately.

### Not in scope here

Write receipts. 04 D7 already fixed their shape (every write states the
resulting gauge), and 07 established that every *win* rides the receipt of the
write that caused it rather than earning a push.

## Resolution — 2026-08-30

Mocked as three live, click-through Telegram chat threads at
[`prototypes/20-telegram-message-shapes.html`](../../prototypes/20-telegram-message-shapes.html)
— rendered inside an actual Telegram chat shell in Telegram's own visual
language, not Sodium, since these aren't web screens. The Check-in got a
three-way contest; the Last Call and the 1st-of-month Check-in each got one
confident design inheriting the winner.

### D1 — The real constraint wasn't named in the ticket, and it's what decided everything

A Telegram inline keyboard attaches **below an entire message** — you cannot
interleave button rows between lines of text inside one bubble. Every
question sharing a bubble has to share that bubble's *one* keyboard,
disambiguated by label ("1. Yes", "2. Log progress"...). That single fact is
what the three variants actually disagreed about, more than any question of
tone or icon choice.

### D2 — Paired bubbles wins: one bubble per question, one silent trailer for the rest

Three variants were built and screen-tested against a live iPhone-SE fold
line (667pt visible chat height):

- **A — One card.** Everything — greeting, day-ahead, all three questions,
  tail link, four fact lines, the quote — in one bubble, one grouped
  keyboard at the very bottom. **Failed the one-screen test**: the buttons
  landed ~140px past the fold. Most literal "one message," but only literal
  because Telegram's keyboard-per-bubble rule forced everything above it
  into a wall.
- **B — Paired bubbles (chosen).** A silent, non-buzzing context bubble
  (greeting + day-ahead), then each of the three questions in its own
  bubble with its own unambiguous keyboard directly beneath it, then the
  tail link, then one more silent bubble holding every fact line and the
  quote. Six bubbles, sent as one rapid burst; only the first triggers the
  phone's buzz (Telegram's `disable_notification` on the rest), so it is
  still **one interruption** in 07 D2's sense — the phone buzzes once, not
  three times. Clears the fold with room to spare.
- **C — Tier-weighted.** Gave the single **repair** question its own bubble
  and an explanatory line, batched **prevent** + **exit** into a shared
  bubble with a labeled two-row keyboard. Makes the tier ordering visually
  felt, but reintroduces A's label-matching cost one tier down.

**B is the answer.** It also solves a requirement the contest wasn't
explicitly judged on: **the fact/question distinction is structural, not
stylistic.** Fact lines carry no keyboard at all — they physically cannot
look answerable, because nothing sits under them in a client whose bubble
styling this project doesn't control. That is a stronger guarantee than any
font-weight or color choice could give.

### D3 — Last Call and the 1st-of-month Check-in inherit B unchanged

- **Last Call**: same paired-bubble shape, capped at three at-risk items,
  each its own bubble and button. No tier tags — LVTM-0023 D8 already makes
  every candidate *prevent*-tier by construction, so there's nothing to
  render beyond magnitude order. The Motivation clip rides the trailing
  silent bubble, exactly where the quote sits on the Check-in.
- **1st-of-month Check-in**: identical questions-bubbles to any other
  morning — 07 D6 only swaps what rides the *silent* trailing bubble. The
  quote is replaced by the coaching note in full plus a deep link to
  Growth. Because the note still has to fit inside one Telegram message,
  07 D6's "the length limit is the feature" is enforced by the same bubble
  that would otherwise hold four fact lines and a one-line quote — no
  separate size budget needed.

### Downstream

- ⚠️ **CONTEXT.md's `Check-in` and `Last Call` entries are amended** with
  one line each naming the paired-bubble delivery shape and the
  single-buzz property, so a build session doesn't have to rediscover the
  Telegram keyboard constraint from scratch. Amended in this commit.
- No new ADR. This is an implementation shape for an already-settled
  domain decision (LVTM-0015's three push kinds, LVTM-0023's tier), not a
  new domain rule — nothing here changes what is asked or when.
- [21 — Empty states & the app shell](../shipped/21-empty-states-and-app-shell.md)
  is now the map's only remaining open ticket.
