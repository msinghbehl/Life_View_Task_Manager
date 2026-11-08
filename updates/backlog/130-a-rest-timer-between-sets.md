# 130 — A rest timer between sets

Status: needs-spec
Batch: gym ideas from openGym (128–136)

After you log a set, `/train` starts a rest countdown and keeps the phone
screen awake while a Session is open (Screen Wake Lock API, where the
browser supports it). Borrowed from openGym's `rest-alert.js`.

Constraints:

- Page-only state. Nothing stored, no API route, no migration.
- **No Telegram push.** LVTM-0015 allows three push kinds, and a rest
  alert is none of them. Any alert is in the page (vibrate/flash where
  supported).
- One rest length per Session to start (a constant, overridable on the
  page). Per-exercise rest is out of scope until asked for.
- Respects `prefers-reduced-motion`; figures in JetBrains Mono (LVTM-0036).
