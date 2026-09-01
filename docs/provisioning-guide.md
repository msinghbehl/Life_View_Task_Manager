# Provisioning guide: getting from "code exists" to "the 14 days are running"

This is the missing piece [docs/cutover-runbook.md](cutover-runbook.md)
deliberately doesn't cover: **how do I actually get the VPS, the tokens,
and the keys, and where do they go?** Follow this guide start to finish
once, then use the runbook for the ongoing T−1 → T+14 → flip checklist.

Nothing here can be done for you inside this repo — every step below is
an account you create, a key you generate, or a command you run on a
machine this session has no access to. This is the exact, concrete
version of that.

## What you're building

```
Your phone/Mac  ──[Tailscale, no public internet]──  VPS (~$4-6/mo)
                                                        │
                                                        ├── uvicorn api:app   (port 8000, Tailscale-only)
                                                        ├── python bot.py    (long-polls Telegram directly)
                                                        └── lifeview.db      (one SQLite file, WAL mode)

Telegram (globally reachable, independent of Tailscale) ──▶ bot.py
```

Two things reach the outside world from the VPS: Tailscale (for you, to
open the web app) and an outbound-only long-poll connection to
`api.telegram.org` (for the bot). Nothing else is exposed — there is no
public port to secure, which is why there's no login screen anywhere in
this app.

---

## 1. Get a VPS

Any provider offering a small Linux box works — this app needs
essentially no resources (SQLite + two lightweight Python processes for
one user). Pick one:

- **Hetzner Cloud** — cheapest (CX22, ~€4/mo), EU-based.
- **DigitalOcean** — $6/mo droplet, more hand-holding in their docs if
  you've never done this before.
- **Vultr / Linode** — similar pricing to DigitalOcean.

Steps (same shape on all three):

1. Sign up, add a payment method.
2. Create a new server/droplet:
   - **Image**: Ubuntu 24.04 LTS (or 22.04 — either is fine).
   - **Size**: the smallest/cheapest tier. 1 vCPU, 1GB RAM is more than
     enough.
   - **Auth**: upload your SSH public key (`~/.ssh/id_ed25519.pub` or
     similar — run `ssh-keygen -t ed25519` on your Mac first if you don't
     have one) rather than a password.
   - **Region**: whichever is closest to you (only affects latency, not
     correctness — Tailscale tunnels through it regardless).
3. Once it boots, note its public IP and SSH in:
   ```bash
   ssh root@<the-ip-the-provider-gave-you>
   ```
4. Create a non-root user to run the app as (don't run it as root):
   ```bash
   adduser deploy
   usermod -aG sudo deploy
   rsync --archive --chown=deploy:deploy ~/.ssh /home/deploy
   ```
   From now on, SSH in as `ssh deploy@<ip>` instead of root.

You now have a VPS. It costs money starting now — that's the "~$4-5/mo"
this project's docs have referenced throughout.

## 2. Install Tailscale — on the VPS, your Mac, and your phone

This is what makes the VPS reachable *only* by you, with no public port.

**On the VPS:**
```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
```
This prints a URL — open it in a browser (on any device) to authenticate
the VPS into your Tailscale account (sign up at
[tailscale.com](https://tailscale.com) first if you haven't; the free
tier covers this easily).

**On your Mac and iPhone:** install the Tailscale app from the App
Store / [tailscale.com/download](https://tailscale.com/download), sign
into the *same* account. All three devices (VPS, Mac, phone) now share
one private network.

**Find the VPS's Tailscale name:**
```bash
tailscale status
```
Note the VPS's entry — it'll show something like
`vps-name.your-tailnet.ts.net`. That hostname is how you'll reach it from
your phone/Mac from now on, from anywhere, without the VPS's public IP
ever mattering again. (Optional but recommended: in the VPS provider's
firewall/security-group settings, block all public inbound ports except
SSH — Tailscale doesn't need any public port open, it punches through on
its own.)

## 3. Get the two credentials the app needs

### 3a. A Telegram bot token — for the *new* bot only

Task_IQ already has its own token; leave it alone. You're creating one
new bot for this project.

1. In Telegram, message **[@BotFather](https://t.me/BotFather)**.
2. Send `/newbot`.
3. Give it a display name (anything — e.g. "Life View").
4. Give it a username ending in `bot` (e.g. `LifeViewCaptureBot`) —
   Telegram enforces this suffix.
5. BotFather replies with an **HTTP API token** — a long string like
   `123456789:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw`. Copy it somewhere safe;
   this is your `TELEGRAM_BOT_TOKEN`.
6. **Give it a distinct avatar and name right now** — this is not
   optional polish. Ticket 31's own words: the two-bot mix-up has *no
   code fix*, and a distinct avatar is the only mitigation.
   - `/setuserpic` → send a photo (anything visually different from
     Task_IQ's bot).
   - `/setdescription` → a one-line description if you want.
7. **Check Task_IQ's bot also has a distinct avatar/name set.** If it's
   still using Telegram's default blank avatar, message *its* BotFather
   entry (same `/setuserpic` flow) so the two are visually
   unmistakable in your chat list.

### 3b. An OpenRouter API key — for the classifier

1. Sign up at [openrouter.ai](https://openrouter.ai).
2. Add a small amount of credit — $5–10 is enough for months at this
   project's expected volume (~$0.25–1/month, per ticket 04 D9's own
   arithmetic).
3. Go to **Keys** in the dashboard → **Create Key**. Copy it — this is
   your `OPENROUTER_API_KEY`.
4. Nothing else to configure here — the model tier and fallback list are
   already set to sensible mid-tier defaults in this repo's
   `.env.example` (`anthropic/claude-3.5-haiku`, with Gemini Flash and
   GPT-4o-mini as fallbacks). Only change `OPENROUTER_MODEL`/
   `OPENROUTER_FALLBACKS` if you specifically want a different model —
   avoid a frontier model here, it roughly triples the running cost for
   no capability this task needs.

You now have the two secrets. Nowhere else needs them — not GitHub, not
any config file that gets committed. They go in `.env` on the VPS only
(step 6).

## 4. Get the code onto the VPS

This repo is already pushed to GitHub
(`github.com/msinghbehl/Life_View_Task_Manager`). On the VPS:

```bash
sudo apt update && sudo apt install -y git
git clone https://github.com/msinghbehl/Life_View_Task_Manager.git
cd Life_View_Task_Manager
```

If you make local changes on your Mac later, `git push` from the Mac and
`git pull` on the VPS to update it — there's no CI/CD pipeline here, this
is a manual pull-to-deploy for a single-user project.

## 5. Install dependencies and build

**Python:**
```bash
sudo apt install -y python3 python3-venv python3-pip
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e .
```
This reads `pyproject.toml` and installs `fastapi`, `uvicorn`, `httpx`
— everything both `api.py` and `bot.py` need.

**Node (to build the web frontend):**
```bash
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt install -y nodejs
cd web
npm install
npm run build
cd ..
```
This produces `web/dist/` — `api.py` automatically serves it once it
exists (it's guarded to skip the static mount entirely if you haven't
built it yet, so order doesn't matter much, but build it before you
expect the web app to load).

## 6. Configure `.env`

```bash
cp .env.example .env
nano .env   # or vim, whatever's on the box
```

Fill in exactly these two values from step 3 (leave everything else at
its default):

```bash
TELEGRAM_BOT_TOKEN=<the token BotFather gave you in 3a>
OPENROUTER_API_KEY=<the key from OpenRouter in 3b>
```

Lock the file down (it holds secrets):
```bash
chmod 600 .env
```

⚠️ **This app does not auto-load `.env` on its own** — `api.py`/`bot.py`
read straight from the process environment (`os.environ`), by design (no
new dependency for it). Step 7's systemd units load `.env` for you via
`EnvironmentFile=`, so once that's set up you never have to think about
this again — just don't try to `python bot.py` directly in a bare shell
and wonder why it can't find the token; either `set -a && source .env &&
set +a` first, or just use the systemd services below.

## 7. First run — sanity-check before wiring up supervision

With the venv still active:

```bash
set -a; source .env; set +a
python bot.py
```

Expected: it starts long-polling silently (no errors) and prints
nothing further. `Ctrl+C` to stop it once you've confirmed it doesn't
immediately crash — a crash here almost always means `TELEGRAM_BOT_TOKEN`
is wrong or missing.

This first run also **creates and migrates `lifeview.db`** — both
`bot.py` and `api.py` run every migration automatically at startup, so
there is no separate "run migrations" command. Confirm it worked:

```bash
sqlite3 lifeview.db "SELECT label FROM area ORDER BY id;"
```
You should see exactly: `Fitness`, `Financial`, `Work`, `Career`,
`Personal`, `Leisure`, `Unsorted` — seven rows, nothing else. That's
`tests/test_cutover_empty_start.py`'s own assertion, now checked against
the *real* file instead of a test fixture.

## 8. Run both processes permanently, under systemd

Create two service files.

`/etc/systemd/system/lifeview-api.service`:
```ini
[Unit]
Description=Life View Task Manager - API + web UI
After=network.target

[Service]
Type=simple
User=deploy
WorkingDirectory=/home/deploy/Life_View_Task_Manager
EnvironmentFile=/home/deploy/Life_View_Task_Manager/.env
ExecStart=/home/deploy/Life_View_Task_Manager/.venv/bin/uvicorn api:app --host 127.0.0.1 --port 8000
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

`/etc/systemd/system/lifeview-bot.service`:
```ini
[Unit]
Description=Life View Task Manager - Telegram bot + notifier
After=network.target

[Service]
Type=simple
User=deploy
WorkingDirectory=/home/deploy/Life_View_Task_Manager
EnvironmentFile=/home/deploy/Life_View_Task_Manager/.env
ExecStart=/home/deploy/Life_View_Task_Manager/.venv/bin/python bot.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

(Adjust the paths if your username or clone location differ.)

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now lifeview-api lifeview-bot
sudo systemctl status lifeview-api lifeview-bot   # both should say "active (running)"
```

**Reboot drill** (ticket 31 names this as a gate item for Task_IQ, and
it's just as worth doing for the new services):
```bash
sudo reboot
# wait ~30s, then reconnect:
ssh deploy@<vps-tailscale-name>
sudo systemctl status lifeview-api lifeview-bot
```
Both should be `active (running)` again with no manual intervention —
that's what `enable` (as opposed to just `start`) buys you.

## 9. Expose the web app over Tailscale HTTPS

```bash
sudo tailscale serve --bg 8000
```
(On older Tailscale versions the syntax is
`sudo tailscale serve https / http://127.0.0.1:8000` — run `tailscale
serve --help` if the above doesn't work on your version.)

From your phone (with the Tailscale app running/connected), open:
```
https://<your-vps-name>.<your-tailnet>.ts.net
```
You should see the app's Today screen. **Add to Home Screen** from your
phone's browser share sheet now — this is what makes it launch
chrome-free like a real app.

## 10. Set up nightly backups

```bash
mkdir -p /home/deploy/backups
```

Add a cron entry (`crontab -e` as the `deploy` user) — `scripts/backup.py`
takes a `snapshot`/`restore` subcommand, not bare positional args:
```cron
0 3 * * * /home/deploy/Life_View_Task_Manager/.venv/bin/python /home/deploy/Life_View_Task_Manager/scripts/backup.py snapshot /home/deploy/Life_View_Task_Manager/lifeview.db /home/deploy/backups --tier daily >> /home/deploy/backups/backup.log 2>&1
```

Run it once by hand right now rather than waiting for 3am, then do the
restore drill the runbook asks for — this is a **gate item, not a
nice-to-have**, per ticket 31:
```bash
.venv/bin/python scripts/backup.py snapshot lifeview.db /home/deploy/backups --tier daily
# writes /home/deploy/backups/lifeview-daily-<YYYYMMDD>.db -- note that filename, then:
.venv/bin/python scripts/backup.py restore /home/deploy/backups/lifeview-daily-<YYYYMMDD>.db /tmp/restore-test.db
sqlite3 /tmp/restore-test.db "SELECT COUNT(*) FROM area;"   # should say 7
```

## 11. Seed the Motivation library

Message your **new** bot directly in Telegram:
```
/quote The days are long but the decades are short.
```
Send it a photo, a short video, or a voice note too — each becomes a
`clip` in the library. A handful of items is enough for day one.

## 12. Handle Task_IQ's side

This depends on wherever Task_IQ is currently running (its own repo,
`../Task_IQ`, isn't something this guide has visibility into). Whatever
that environment is:

1. Find where its scheduler is registered — something shaped like
   `app.job_queue.run_daily(send_digest, ...)` and
   `reminders.rebuild(app.job_queue)` — and delete just those calls.
   Leave every other handler (its actual capture logic) untouched.
2. Confirm it's under real process supervision that survives a reboot —
   `systemd` if it's on a Linux box, `launchd` if it's on your Mac.
3. Give it a distinct avatar/name via its own BotFather entry if it
   doesn't have one already (step 3a's last bullet).

## 13. Final pre-flight check

Before starting the clock, walk through
[docs/cutover-runbook.md](cutover-runbook.md)'s **T−1** checklist
top to bottom — every item on it should now be checkable, having just
done the corresponding step above:

| Runbook item | Where you just did it |
|---|---|
| Task_IQ under supervision, surviving reboot | Step 12 |
| Task_IQ's scheduler deleted | Step 12 |
| New bot on its own token | Step 3a |
| Backups running before first write | Step 10 |
| Restore drill | Step 10 |
| New bot on the VPS, Tailscale-only | Steps 1–2, 8–9 |
| Two bots, distinct names/avatars | Step 3a |
| Motivation library seeded | Step 11 |
| Fresh DB: 6 Areas + Unsorted, nothing else | Step 7 |

## 14. Start the clock

Once every box above is real, you're at T+0. Start texting the new bot
for everything (Items go to both bots during the window; Goals/Habits/
Allowances/Entries/Readings go to the new bot only), and follow the
runbook's T+0 → T+14 section for what to watch for daily.
