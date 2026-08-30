# 20 — The two Telegram message shapes

Status: ready-for-agent
Type: wayfinder:prototype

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
