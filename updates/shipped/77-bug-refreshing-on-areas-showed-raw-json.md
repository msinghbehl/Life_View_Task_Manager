# 77 — Bug: refreshing on `/areas` showed raw JSON instead of the app

Status: **shipped**
Reported by: the user, 2026-09-13, from real use on both Mac and iPhone

> *"I see this from time to time both on my Mac and iPhone webUI — when I
> refresh, the UI breaks sometimes and I only see this, and even when I
> refresh again it remains the same. I have to go to the actual link again
> and click on it to open, and then it works."*

The screenshot showed the raw `GET /areas` response:
`[{"id":1,"name":"Fitness","pinned":false}, …]`.

## It was never intermittent

Reproduced on the first attempt:

```
GET /areas   Accept: text/html,…   ->  200 application/json   ← the bug
GET /areas   Accept: application/json -> 200 application/json  ← correct
```

⚠️ **The collision is deterministic, and every detail of the report
follows from that.** It only *felt* occasional because of how `/areas`
gets reached:

| How you arrive | What happens |
|---|---|
| Tapping **Areas** in the bottom bar | React Router routes client-side — the server is never asked. Works. |
| **Refreshing** while on `/areas` | A real `GET /areas` hits the server. JSON. |
| Refreshing **again** | Same request, same JSON — hence "it remains the same". |
| Going back to the root link and tapping in | Client-side again. Works. |

Every one of those is exactly what the user described, and none of it is
flaky.

## Root cause: the fix was in a handler that could not run

`api.py` has documented this collision since phase 7, in the SPA
fallback's own docstring:

> *"`/areas` is a genuine namespace collision — it is BOTH a React Router
> page AND a documented `GET /areas` API route — so path shape alone can
> never disambiguate it; `apiClient.ts`'s `request()` now sends an
> explicit `Accept: application/json` on every API call, which this
> handler checks for here."*

The diagnosis and the remedy were both right. The problem is **where the
remedy lived**: an `@app.exception_handler(StarletteHTTPException)`, which
by construction only runs *after routing has already failed to match
anything*. Its own docstring says so, and treats that as the safety
property that stops it shadowing a route.

`/areas` **matches**. `api_routes/areas.py` implements it. So the handler
never ran for the one path it was written about.

⚠️ This is a fix that was correct for unmatched paths and silently absent
for matched ones — the half of the problem nobody re-checked once
`GET /areas` shipped. The test file guarding it even records the route
"moving twice already" as each documented gap got implemented, without
anyone noticing that implementing `/areas` itself re-opened the original
bug.

⚠️ `/areas` is the **only** collision. Every other client route
(`/`, `/growth`, `/inbox`, `/areas/1`, `/create`, `/curate/*`) matches no
API route and reached the app correctly the whole time — verified
path-by-path rather than assumed.

## The fix

A middleware that completes the *same* content negotiation for the case
where a route did match: **a request that explicitly asked for
`text/html` must never be handed JSON.**

⚠️ **Keyed on the response being JSON, not on a list of colliding paths.**
A hand-maintained list is a tripwire — correct until someone adds a route,
and nothing fails when they do. That is precisely the failure mode that
produced this bug in the first place, so repeating it here would be
choosing the same trap twice.

⚠️ **`/docs`, `/redoc`, `/openapi.json` are excluded.**
`/openapi.json` answers a browser navigation with JSON *by definition*,
and a rule keyed purely on "JSON + wants HTML" would swallow it.

⚠️ **Non-browser clients are untouched.** `curl` sends `*/*` and
`apiClient.ts` sends `Accept: application/json`; neither contains
`text/html`. Only a real navigation changes behaviour — confirmed against
the live server for both.

⚠️ **GET/HEAD only.** A POST carrying an HTML `Accept` still receives its
real API response, or a failed write would be reported as a page.

## Verified — mutation-proven in both directions

| Mutation | Caught by |
|---|---|
| Remove the middleware (the original bug) | the refresh-on-`/areas` test |
| Ignore `Accept` and always serve the app | 3 failures — the app's own fetch, `curl`, and `/openapi.json` |
| Drop the `/docs`+`/openapi.json` exclusion | `/openapi.json` served as a page |
| Drop the GET/HEAD guard | the POST test |

The over-correction mutation matters most: the naïve fix — serving the app
for `/areas` unconditionally — trades a broken refresh for a **broken
app**, since the SPA fetches that exact path for its Area names. Three
tests fail on it.

- 2967 Python tests pass (11 new), ruff clean.
- Confirmed live with an iPhone Safari `Accept`/User-Agent: `/areas` now
  returns `text/html`, while the app's own fetch still gets its JSON.

## Noted, not fixed

The Playwright suite runs **156 passed / 29 failed**, and it fails
identically with and without this change (checked by stashing it), so
none of it is related. All 29 are stale visual snapshots from the UI work
in tickets 49–67. They are now actively harmful — a suite that always
fails is one nobody reads — and re-baselining them is worth its own pass.
