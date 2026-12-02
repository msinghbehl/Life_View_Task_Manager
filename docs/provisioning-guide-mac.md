# Provisioning guide: running this on your Mac instead of a VPS

[docs/provisioning-guide.md](provisioning-guide.md) describes the original
plan from [LVTM-0005](adr/0005-single-vps-sqlite-tailscale.md) — a rented
VPS as the Tailscale node. That guide is **not wrong, just parked**: most
VPS providers want a 12-month term to hit their advertised price, which
isn't worth committing to before this tool has proven it's worth keeping
around. This guide runs the exact same architecture with your Mac standing
in for the VPS — same "no public port, no login screen" shape, same two
processes, same one SQLite file. Nothing in the codebase changes; only
*where it runs* does. Move to a VPS later by following the other guide —
nothing here is a dead end.

```
Your phone   ──[Tailscale, no public internet]──   Your Mac
                                                       │
                                                       ├── uvicorn api:app   (port 8000, Tailscale-only)
                                                       ├── python bot.py    (long-polls Telegram directly)
                                                       └── lifeview.db      (one SQLite file, WAL mode)

Telegram (globally reachable, independent of Tailscale) ──▶ bot.py
```

The one real tradeoff: a VPS is *always* on. Your Mac is on when your Mac
is on. You told this session it stays awake most of the time, so this is
close to the VPS experience — but if it ever sleeps or reboots, the bot
and web app go dark until it's back, with no data lost (Telegram queues
messages; launchd relaunches both processes the moment the Mac is up).

## What's already done

Checked directly on this machine before writing this guide — you can skip
straight past these:

- ✅ Homebrew, Python 3.14, Node 25, npm all installed
- ✅ `.venv` exists with `fastapi`, `uvicorn`, `httpx` installed (`pip install -e .` already ran)
- ✅ `web/dist/` already built — the web UI is ready to serve
- ✅ `lifeview.db` already exists and is migrated: `Fitness, Financial, Work, Career, Personal, Leisure, Unsorted` — the correct fresh-start state
- ✅ `.env` created from `.env.example` (still needs your two secrets — step 3 below)
- ✅ `scripts/run_api.sh` / `scripts/run_bot.sh` — wrapper scripts that load `.env` and exec the real process, so launchd never needs secrets in a plist
- ✅ Three launchd service definitions written to `~/Library/LaunchAgents/` (`com.lifeview.api.plist`, `com.lifeview.bot.plist`, `com.lifeview.backup.plist`) — **not loaded yet**, see step 6
- ✅ `~/LifeView-backups/` created for backup snapshots (kept outside the repo, same as the VPS guide's `/home/deploy/backups`)
- ✅ `logs/` added to `.gitignore` — launchd writes each service's stdout/stderr there

What's left is the parts only you can do: install Tailscale, get two API
credentials, fill in `.env`, and flip the services on.

## 1. Install Tailscale

I started this but it stalled on a password prompt I can't answer from
here. Run this yourself in Terminal (enter your Mac password when asked):

```bash
brew install --cask tailscale-app
```

Then:
1. Open **Tailscale** from Applications (or the menu bar once it launches).
2. It'll ask you to sign in — use the same account you'll use on your
   phone (sign up free at [tailscale.com](https://tailscale.com) if you
   haven't already).
3. macOS will likely prompt you to approve a system extension: **System
   Settings → General → Login Items & Extensions → Network Extensions**
   (or **Privacy & Security**, depending on macOS version) — allow it.
4. **On your iPhone**: install the Tailscale app from the App Store, sign
   into the *same* account.

Confirm both devices see each other:
```bash
tailscale status
```
Note your Mac's tailnet name from this output — something like
`your-mac-name.your-tailnet.ts.net`. That's how your phone will reach the
app from now on, from anywhere, without your home network or Mac's local
IP ever mattering.

(Optional but matches the VPS guide's spirit: nothing on your Mac needs a
public port opened for this — Tailscale punches through NAT on its own, so
there's nothing to configure in your router.)

## 2. Get the two credentials the app needs

Identical to the VPS guide's step 3 — reproduced here so you don't need to
flip between documents.

### 2a. A Telegram bot token — for the *new* bot only

Task_IQ already has its own token; leave it alone. You're creating one new
bot for this project.

1. In Telegram, message **[@BotFather](https://t.me/BotFather)**.
2. Send `/newbot`.
3. Give it a display name (anything — e.g. "Life View").
4. Give it a username ending in `bot` (e.g. `LifeViewCaptureBot`).
5. BotFather replies with an **HTTP API token** — copy it; this is your
   `TELEGRAM_BOT_TOKEN`.
6. **Give it a distinct avatar and name right now** — not optional. The
   two-bot mix-up has no code fix; a distinct avatar is the only
   mitigation.
   - `/setuserpic` → send a photo (visually different from Task_IQ's bot).
   - `/setdescription` → a one-line description if you want.
7. Check Task_IQ's bot also has a distinct avatar/name — if it's still
   blank, set one via its own BotFather entry too.

### 2b. An OpenRouter API key — for the classifier

1. Sign up at [openrouter.ai](https://openrouter.ai).
2. Add a small amount of credit — $5–10 covers months at this project's
   expected volume (~$0.25–1/month).
3. **Keys** → **Create Key**. Copy it; this is your `OPENROUTER_API_KEY`.
4. Leave `OPENROUTER_MODEL` / `OPENROUTER_FALLBACKS` at their defaults in
   `.env.example` unless you specifically want a different model.
5. ⚠️ **New since this guide was first written: voice notes are now
   transcribed and captured** (previously they were filed as Motivation
   clips — a bug, now fixed). This needs a genuinely audio-capable model,
   which `OPENROUTER_MODEL`'s mid-tier default is not. `OPENROUTER_VOICE_MODEL`
   in `.env.example` already defaults to one that works
   (`google/gemini-3.7-flash`), so **no `.env` change is required** — add
   the line only if you want to override it. Audio tokens price higher
   than text, so a voice-heavy habit will add more than the ~$0.25–1/month
   estimate above, which covered typed classification only.

## 3. Fill in `.env`

`.env` already exists in the repo root (copied from `.env.example`, and
already `chmod 600`). Open it in your editor of choice and fill in just
these two lines — leave everything else at its default:

```bash
TELEGRAM_BOT_TOKEN=<the token BotFather gave you>
OPENROUTER_API_KEY=<the key from OpenRouter>
```

Do this directly in the file, not by pasting the values into chat.

## 4. Sanity-check before wiring up supervision

From the repo root, with the venv active:

```bash
set -a; source .env; set +a
python bot.py
```

Expected: it starts long-polling silently, no errors. `Ctrl+C` once
you've confirmed it doesn't immediately crash — a crash here almost always
means `TELEGRAM_BOT_TOKEN` is wrong or missing. Since `lifeview.db`
already exists and is migrated, this run won't re-create it — that already
happened.

Ask me to run this for you once `.env` is filled in and I'll do a quick
background check instead, if you'd rather not context-switch to Terminal.

## 5. Prevent App Nap / sleep interference

You said this Mac stays on and awake most of the time, so this is a light
touch, not a full rebuild of your power settings:

**System Settings → Battery/Energy Saver** (wording varies by macOS
version) → enable **"Prevent automatic sleeping when the display is off"**
(on desktops this is usually already the default; on a laptop kept plugged
in, check it explicitly under the *power adapter* profile).

launchd (next step) already handles "restart if the process dies" — this
setting only covers the separate case of the whole machine sleeping.

## 6. Turn on the two services

The plists are already written and validated
(`~/Library/LaunchAgents/com.lifeview.api.plist` and
`com.lifeview.bot.plist`). Once `.env` has real values (step 3), load
them:

```bash
launchctl load ~/Library/LaunchAgents/com.lifeview.api.plist
launchctl load ~/Library/LaunchAgents/com.lifeview.bot.plist
```

Check both are running:
```bash
launchctl list | grep lifeview
```
You should see two `com.lifeview.*` entries with PIDs and a `0` (not
negative) last-exit-status. If something looks wrong, the logs are in
`logs/api.log` / `logs/api.error.log` / `logs/bot.log` /
`logs/bot.error.log` in the repo root.

**Reboot drill** (worth doing once, same as the VPS guide's gate item):
```bash
sudo reboot
```
Log back in, wait ~30s, then:
```bash
launchctl list | grep lifeview
```
Both should be running again with no manual step — that's what
`RunAtLoad` + `KeepAlive` buy you, the launchd equivalent of systemd's
`enable --now`.

To stop either service later: `launchctl unload ~/Library/LaunchAgents/com.lifeview.api.plist` (swap in `.bot.plist` for the other).

## 7. Expose the web app over Tailscale HTTPS

Once Tailscale is installed and signed in (step 1):

```bash
tailscale serve --bg 8000
```
(If your Tailscale version uses older syntax:
`tailscale serve https / http://127.0.0.1:8000`.)

From your phone (Tailscale app running), open:
```
https://<your-mac-name>.<your-tailnet>.ts.net
```
You should see the Today screen. **Add to Home Screen** from the share
sheet now — this is what makes it launch chrome-free like a real app.

## 8. Turn on nightly backups

Already written: `com.lifeview.backup.plist`, scheduled for 3:00am daily,
writing snapshots to `~/LifeView-backups/`. Load it:

```bash
launchctl load ~/Library/LaunchAgents/com.lifeview.backup.plist
```

Then do the restore drill by hand right now rather than waiting for 3am —
this is a **gate item, not a nice-to-have**:

```bash
.venv/bin/python scripts/backup.py snapshot lifeview.db ~/LifeView-backups --tier daily
# writes ~/LifeView-backups/lifeview-daily-<YYYYMMDD>.db -- note the filename, then:
.venv/bin/python scripts/backup.py restore ~/LifeView-backups/lifeview-daily-<YYYYMMDD>.db /tmp/restore-test.db
sqlite3 /tmp/restore-test.db "SELECT COUNT(*) FROM area;"   # should say 7
```

Since this all lives on one physical machine now (no separate VPS + your
Mac as two copies), it's worth occasionally copying `~/LifeView-backups/`
somewhere off this Mac too — an external drive or cloud folder — so a
lost/stolen laptop doesn't take your only backup with it. Not automated
here; a manual habit is enough for a single-user personal tool at this
stage.

## 9. Seed the Motivation library

Message your **new** bot directly in Telegram:
```
/quote The days are long but the decades are short.
```
Send it a photo, a short video, or a voice note too — each becomes a
`clip` in the library. A handful of items is enough for day one.

## 10. Handle Task_IQ's side

Same as the VPS guide's step 12, unchanged by this switch:

1. Find Task_IQ's scheduler registration (`app.job_queue.run_daily(...)`,
   `reminders.rebuild(...)`) and delete just those calls. Leave its
   capture logic untouched.
2. Confirm Task_IQ is under real process supervision that survives a
   reboot — `launchd` if it also runs on this Mac, whatever's appropriate
   if it runs elsewhere.
3. Give it a distinct avatar/name via its own BotFather entry if it
   doesn't have one (step 2a's last bullet).

## 11. Final pre-flight check

Walk [docs/cutover-runbook.md](cutover-runbook.md)'s **T−1** checklist —
every item should now be checkable:

| Runbook item | Where you just did it |
|---|---|
| Task_IQ under supervision, surviving reboot | Step 10 |
| Task_IQ's scheduler deleted | Step 10 |
| New bot on its own token | Step 2a |
| Backups running before first write | Step 8 |
| Restore drill | Step 8 |
| New bot on your Mac, Tailscale-only | Steps 1, 6–7 |
| Two bots, distinct names/avatars | Step 2a |
| Motivation library seeded | Step 9 |
| Fresh DB: 6 Areas + Unsorted, nothing else | Already confirmed above |

## 12. Start the clock

Once every box above is real, you're at T+0. Follow the runbook's
T+0 → T+14 section for what to watch for daily.

## Running from a deploy checkout (ticket 126)

Steps 1–12 set the services up to run **this dev checkout**: launchd
serves its `web/dist` and writes its `lifeview.db`. So a `npm run build`
here ships unreviewed work to your phone, and a migration file goes live
on the next restart. `scripts/deploy.sh` moves the live app into its own
folder, which only ever receives committed `main`:

| Path | What |
|---|---|
| `~/LifeView/app` | a clone of `main` that launchd runs |
| `~/LifeView/data/lifeview.db` | the database, outside every checkout |
| `~/LifeView/logs` | the services' logs |
| `~/LifeView-backups` | unchanged |

```bash
scripts/deploy.sh doctor        # read-only: which tree is live right now
scripts/deploy.sh setup         # clone main, venv, npm ci, build. Touches no service
scripts/deploy.sh render /tmp/lv-plists   # optional: review the new plists first
scripts/deploy.sh cutover       # one time, at a quiet moment
```

`cutover` runs six checked steps, and stops at the first that fails:

1. Snapshots `lifeview.db` to `~/LifeView-backups` as
   `lifeview-pre-cutover-<date>-<time>.db`, so it never collides with the
   nightly `lifeview-daily-<date>.db`. It refuses if `~/LifeView/app` is
   not exactly `main`; run `setup` again after any new commit.
2. Stops `com.lifeview.api`, `.bot` and `.backup`.
3. Moves `lifeview.db`, with its WAL folded in, to `~/LifeView/data`. It
   refuses if anything still has the file open, or if a database is
   already there.
4. Copies `.env` to the app, pointing `LVTM_DB_PATH` at the moved
   database.
5. Saves the old plists to `~/LifeView/launchd-previous` and installs
   ones rendered from `deploy/launchd/`.
6. Starts the services, then waits for `/health`.

Close anything holding the database first, such as a SQLite viewer or a
`scripts/*.py` run. `scripts/deploy.sh rollback` undoes all of it: it
moves the database back and restores the saved plists.
`tests/test_deploy.py` runs both, in a sandbox, against real SQLite
files.

After cutover, deploying is one command, and the section below no longer
applies:

```bash
scripts/deploy.sh ship    # pull main (fast-forward only), pip, npm ci, build, pre-ship snapshot, restart, /health, read-only smoke GETs
```

### The offsite copy of the code (ticket 157)

Every good `ship` ends by pushing a private, scrubbed copy of `main`'s
full history to a GitHub repo of its own. It is never `origin`, which is
public. The database and its backups stay on this Mac. It needs three
things, once:

```bash
.venv/bin/pip install -e '.[dev]'                 # git-filter-repo, into this venv only
gh auth status                                     # gh must be signed in: it confirms the repo is private
git config lifeview.offsite https://github.com/<you>/<private-repo>.git
scripts/offsite.sh dry-run                         # rewrite + check, no push: counts before and after
```

`scripts/offsite.sh push` (which `ship` runs after its smoke test) fetches
`main` alone into a throwaway bare copy under the temp directory. It never
touches a tag, another branch, or this checkout's refs. It replaces every
private name from the live database, read-only and in any case, with
`[private]`. Then it refuses to push unless the copy's tip tree is
`main`'s, byte for byte, with every commit kept, and nothing private is
left anywhere in the copy's history: names in blobs, messages and paths
(in any case, even split across a line wrap), emails other than `noreply@`
(outside `package-lock.json`, whose authors are third parties), bot
tokens, `sk-` keys, tailnet hostnames other than the documented
placeholders, and any `*.db`, `*.sqlite*` or `.env` ever committed. It
prints counts and masked paths, never a name.

A refusal does not undo the ship. It ends with `shipped <sha>, but the
OFFSITE COPY FAILED: <reason>` and a non-zero exit. With no remote
configured, `ship` says it skipped; `LV_OFFSITE=0` skips it on purpose.
`scripts/deploy.sh doctor` shows the remote, whether `gh` says it is
private, and the last pushed `main` against the current one.

⚠️ A word that is a private name only by coincidence (a generic noun
that matches a name in another case) makes the scrub change the current
tree, so the push is refused with the paths listed. Rename the word, or
add the name to `ALWAYS_FINE` in `scripts/privacy_scan.py` if it alone
tells a stranger nothing about you.

To run a `scripts/*.py` tool against the live data, pass
`--db ~/LifeView/data/lifeview.db`. Without it, a script uses this
checkout's `lifeview.db`, which after cutover is not the live one.

## Updating after a code change

> **Before cutover only.** After `scripts/deploy.sh cutover`, use
> `scripts/deploy.sh ship` instead.

Every code change so far has come as a git commit on this Mac directly
(no CI/CD yet), so "deploy" just means rebuilding the frontend and
restarting the two services so they pick up the new `core/`/`bot.py`/
`api.py` on disk — `launchd` does not watch files for you.

```bash
cd ~/Desktop/…/Life_View_Task_Manager   # or wherever this clone lives
git pull                                 # only if the change came from elsewhere
cd web && npm run build && cd ..
launchctl unload ~/Library/LaunchAgents/com.lifeview.api.plist
launchctl unload ~/Library/LaunchAgents/com.lifeview.bot.plist
launchctl load   ~/Library/LaunchAgents/com.lifeview.api.plist
launchctl load   ~/Library/LaunchAgents/com.lifeview.bot.plist
sleep 2
launchctl list | grep lifeview          # both should show a real PID
curl -s http://127.0.0.1:8000/health    # {"status":"ok"}
```

⚠️ **A `launchctl load` on a service that's already loaded silently
no-ops** — it does *not* restart the running (old) process. Always
`unload` first, or you'll believe you've deployed new code while the
old process keeps running untouched. This is exactly what happened
during the 2026-09-05 stabilization pass: both services kept running
code from before that session's fixes until explicitly unloaded and
reloaded.

Any new numbered migration under `migrations/` runs automatically the
moment `api.py` starts (`run_startup_migrations`, in its own
`lifespan` handler) — there is no separate migration step to remember,
just restart the API.

If something looks wrong after restarting, the logs are
`logs/api.log` / `logs/api.error.log` / `logs/bot.log` /
`logs/bot.error.log` in the repo root, same as step 6 above.

## Moving to a VPS later

When it's time: get the VPS, install Tailscale on it instead of relying
on your Mac, `git clone` this repo there, `pip install -e .` +
`npm run build`, copy `.env` over (rotate the secrets if you want to be
careful), and point `tailscale serve` at the VPS instead. Turn off the
`launchctl unload` the three Mac services and optionally copy
`~/LifeView-backups/` to the VPS as its starting backup history. Full
detail is in [docs/provisioning-guide.md](provisioning-guide.md), steps
1, 4–5 and 8–10 specifically — steps 2–3, 6–7, 11–14 you'll have already
done here and mostly just repeat.
