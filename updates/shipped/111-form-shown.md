# 111 — Form, shown

Status: ✅ **SHIPPED 2026-10-03** — `0758028`

> The form panel. ⚠️ Fixed a real bug shipped in 107d: `images_json` holds paths relative to the upstream repo, so every exercise image would have 404'd.
>
> Part of the strength-training build; the full commit table and the
> live state are in [TRAINING-BUILD.md](../shipped/TRAINING-BUILD.md).

Original status below.

Status: **ready-for-agent** — designed 2026-09-27
Depends on: **107** (the Exercise library is seeded there)

The user's *"show me the correct form or right way to do this exercise"*, at the
moment it is needed: standing in the gym, about to do the movement.

## What is shown

From the seeded Exercise row — all public-domain data, no LLM, no network call
at read time except the images:

- **Cues**: `instructions`, the dataset's step-by-step list, rendered as an
  ordered list.
- **Two images**: the dataset ships a start and end frame per exercise
  (`images_json`), which read as a two-position diagram of the movement.
- **The mechanical facts**: primary/secondary muscles, `force` (push/pull),
  `mechanic` (compound/isolation), `equipment`, `level`.
- **`demo_url`** — an optional link the user pastes per exercise, for a video
  they trust (Jeff Nippard and similar).

⚠️ **We link to video; we never host or embed it.** The cues and images are
public domain and ours to serve. A third party's demonstration video is theirs,
and `demo_url` opening in a new tab is the only honest treatment.

⚠️ **Never generate form advice with an LLM.** Bad cues under load injure
people, and a model's confident paraphrase of a squat is precisely the
*"confident-sounding wrong answer"*
[70](./70-design-a-fitness-coach-over-food-weight-and-workouts.md) warns about,
with the worst possible failure mode. Cues are reference data or they are
absent.

## Where it renders

A **Sheet** (`web/src/components/ui/Sheet.tsx`) from the `ⓘ form` control on
each exercise on `/train`, and from the Program editor.

⚠️ That component had a hand-rolled focus trap that could freeze Tab entirely —
disabled controls were in the focusable list and `preventDefault` blocked the
browser's own recovery. It is fixed; do not reintroduce the pattern, and verify
Tab and Escape behaviour in the e2e test.

## Images

Served from the source repo's raw URLs, not vendored — 97 MB of images against a
*"keep dependencies minimal"* convention is not worth it for a single-user app
whose phone has internet even when the API is Tailscale-only.

- Explicit `width` and `height` on every image (no layout shift).
- `loading="lazy"` — a form Sheet is never above the fold.
- ⚠️ The CSP's `img-src` must be widened for exactly that origin and no other.
- ⚠️ **They are not in the offline cache.** Ticket 21 sized it at `Today` plus
  the app shell; `/train` and its images stay dark without a network. Show the
  neutral unreachable state, not an error.

## Tests

1. **An exercise with no `demo_url` renders without an empty link**, not a dead
   `<a>`.
2. **An exercise whose `images_json` is empty renders cues alone** — 30 of 876
   rows have no `force`, and image coverage is not guaranteed either.
3. **The Sheet traps focus and releases it on Escape**, with a disabled control
   present. *The regression test for the frozen-Tab bug.*
4. **Cues are rendered as text, never as HTML.** Assert an injected
   `<script>` in a cue string is escaped — the import is public data from a
   third party and is untrusted input at a system boundary.
5. **No LLM is called** on any form path.
