#!/bin/bash
# Run the live app from its own checkout, not the dev tree (ticket 126, item 1).
#
#   ~/LifeView/app    a clone of this repo's main: what launchd runs
#   ~/LifeView/data   lifeview.db, outside every checkout
#   ~/LifeView/logs   the services' stdout/stderr
#
# Before `cutover`, launchd runs this dev checkout, so `npm run build` here
# ships to your phone and a new migration goes live on the next restart.
# After it, the dev tree is only a dev tree, and `ship` is the only way a
# change reaches the app: committed `main`, fast-forward only.
#
#   scripts/deploy.sh doctor     read-only: what runs where
#   scripts/deploy.sh setup      clone, venv, npm ci, build (touches no service)
#   scripts/deploy.sh render DIR write the launchd plists into DIR, for review
#   scripts/deploy.sh cutover    one time: back up, stop, move the DB, switch, start
#   scripts/deploy.sh rollback   undo cutover
#   scripts/deploy.sh ship       pull main into the app, rebuild, restart
#
# Every path and the launchctl/curl commands can be overridden (LV_*), which
# is how tests/test_deploy.py runs cutover and rollback in a sandbox.
set -euo pipefail

DEV="${LV_DEV:-$(cd "$(dirname "$0")/.." && pwd)}"
LV_HOME="${LV_HOME:-$HOME/LifeView}"
APP="$LV_HOME/app"
DATA="$LV_HOME/data"
LOGS="$LV_HOME/logs"
PREVIOUS="$LV_HOME/launchd-previous"
BACKUPS="${LV_BACKUPS:-$HOME/LifeView-backups}"
AGENTS="${LV_AGENTS:-$HOME/Library/LaunchAgents}"
LAUNCHCTL="${LV_LAUNCHCTL:-launchctl}"
HEALTH_URL="${LV_HEALTH_URL:-http://127.0.0.1:8000/health}"
DOMAIN="gui/$(id -u)"
SERVICES=(api bot backup)

say() { printf '  %s\n' "$*"; }
die() { printf 'deploy.sh: %s\n' "$*" >&2; exit 1; }

installed_workdir() {  # the WorkingDirectory launchd currently uses for a service
  local plist="$AGENTS/com.lifeview.$1.plist"
  [ -f "$plist" ] || { echo "(not installed)"; return; }
  /usr/libexec/PlistBuddy -c "Print :WorkingDirectory" "$plist" 2>/dev/null || echo "(none)"
}

is_cut_over() { [ "$(installed_workdir api)" = "$APP" ]; }

render() {  # render DIR: every template, with this machine's paths
  local out="$1" t name
  mkdir -p "$out"
  for t in "$DEV"/deploy/launchd/*.plist.in; do
    name="$(basename "$t" .in)"
    sed -e "s#@APP@#$APP#g" -e "s#@DATA@#$DATA#g" -e "s#@LOGS@#$LOGS#g" \
        -e "s#@BACKUPS@#$BACKUPS#g" "$t" > "$out/$name"
    plutil -lint "$out/$name" >/dev/null || die "rendered $name is not a valid plist"
  done
}

wait_healthy() {
  local i
  for i in $(seq 1 30); do
    curl -fsS "$HEALTH_URL" >/dev/null 2>&1 && { say "API healthy ($HEALTH_URL)"; return; }
    sleep 1
  done
  die "API never answered $HEALTH_URL -- check $LOGS/api.error.log, or run rollback"
}

stop_services() {
  local s
  for s in "${SERVICES[@]}"; do "$LAUNCHCTL" bootout "$DOMAIN/com.lifeview.$s" 2>/dev/null || true; done
}

start_services() {
  local s
  for s in "${SERVICES[@]}"; do "$LAUNCHCTL" bootstrap "$DOMAIN" "$AGENTS/com.lifeview.$s.plist"; done
}

move_db() {  # move_db FROM_DIR TO_DIR: lifeview.db and any WAL sidecars, together
  local from="$1" to="$2" f
  [ -f "$from/lifeview.db" ] || die "no lifeview.db in $from"
  [ -e "$to/lifeview.db" ] && die "$to/lifeview.db already exists; refusing to overwrite it"
  # A process still holding the file would keep writing to the moved inode,
  # or recreate a fresh -wal behind it. bootout can take a moment to land.
  local i wait="${LV_HOLD_WAIT:-10}"
  for i in $(seq 1 "$wait"); do
    lsof "$from/lifeview.db" >/dev/null 2>&1 || break
    [ "$i" = "$wait" ] && die "something still has $from/lifeview.db open: $(lsof -t "$from/lifeview.db" | tr '\n' ' ')"
    sleep 1
  done
  # Fold the WAL into the main file first, so the move cannot split them.
  "$APP/.venv/bin/python" -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute("PRAGMA wal_checkpoint(TRUNCATE)"); c.close()' "$from/lifeview.db"
  mkdir -p "$to"
  for f in lifeview.db lifeview.db-wal lifeview.db-shm; do
    [ -e "$from/$f" ] && mv "$from/$f" "$to/$f"
  done
  return 0
}

write_live_env() {  # the app's .env: the dev one, with the DB pointed at DATA
  [ -f "$DEV/.env" ] || die "no $DEV/.env to copy"
  grep -v '^LVTM_DB_PATH=' "$DEV/.env" > "$APP/.env"
  printf 'LVTM_DB_PATH=%s\n' "$DATA/lifeview.db" >> "$APP/.env"
  chmod 600 "$APP/.env"
}

cmd_doctor() {
  local s
  echo "dev tree:  $DEV"
  echo "app:       $APP $( [ -d "$APP/.git" ] && git -C "$APP" log -1 --format='(at %h %s)' || echo '(not set up)')"
  echo "dev main:  $(git -C "$DEV" log -1 --format='%h %s' main)"
  for s in "${SERVICES[@]}"; do echo "launchd $s runs from: $(installed_workdir "$s")"; done
  if is_cut_over; then
    echo "state:     CUT OVER. The dev tree is not live; deploy with: scripts/deploy.sh ship"
  else
    echo "state:     NOT cut over. This checkout IS the live app (web/dist, lifeview.db)."
  fi
  [ -f "$DATA/lifeview.db" ] && echo "database:  $DATA/lifeview.db" || echo "database:  $DEV/lifeview.db (until cutover)"
}

cmd_setup() {
  [ -d "$APP/.git" ] || git clone --quiet --branch main "$DEV" "$APP"
  git -C "$APP" pull --quiet --ff-only origin main
  [ -x "$APP/.venv/bin/python" ] || "$DEV/.venv/bin/python" -m venv "$APP/.venv"
  "$APP/.venv/bin/pip" install --quiet -e "$APP"
  (cd "$APP/web" && npm ci --silent && npm run build --silent)
  mkdir -p "$DATA" "$LOGS"
  say "set up $APP at $(git -C "$APP" log -1 --format='%h %s'); no service touched"
}

cmd_cutover() {
  is_cut_over && die "already cut over (launchd runs $APP)"
  [ -f "$APP/web/dist/index.html" ] && [ -x "$APP/.venv/bin/python" ] || die "run setup first"
  # The app must be exactly main: a fix lands there and reaches the app only
  # through setup's pull, so a stale app would cut over to code that isn't main.
  if [ -d "$APP/.git" ]; then
    local app_at main_at
    app_at="$(git -C "$APP" rev-parse HEAD)"
    main_at="$(git -C "$DEV" rev-parse main)"
    [ "$app_at" = "$main_at" ] || die "the app is at ${app_at:0:7} but main is at ${main_at:0:7}; run setup first"
  fi
  say "1/6 backing up $DEV/lifeview.db to $BACKUPS"
  "$APP/.venv/bin/python" "$APP/scripts/backup.py" snapshot "$DEV/lifeview.db" "$BACKUPS" --label pre-cutover
  say "2/6 stopping the services"
  stop_services
  mkdir -p "$PREVIOUS"
  for s in "${SERVICES[@]}"; do cp "$AGENTS/com.lifeview.$s.plist" "$PREVIOUS/"; done
  say "3/6 moving the database to $DATA"
  move_db "$DEV" "$DATA"
  say "4/6 writing $APP/.env (LVTM_DB_PATH -> $DATA/lifeview.db)"
  write_live_env
  say "5/6 installing plists that run $APP"
  render "$AGENTS"
  say "6/6 starting the services"
  start_services
  wait_healthy
  say "done. The dev tree is no longer live. Deploy with: scripts/deploy.sh ship"
}

cmd_rollback() {
  [ -d "$PREVIOUS" ] || die "nothing to roll back to ($PREVIOUS is missing)"
  stop_services
  move_db "$DATA" "$DEV"
  cp "$PREVIOUS"/com.lifeview.*.plist "$AGENTS/"
  start_services
  wait_healthy
  say "rolled back: launchd runs $DEV again, with $DEV/lifeview.db"
}

cmd_ship() {
  is_cut_over || die "not cut over yet; run setup, then cutover"
  git -C "$APP" pull --quiet --ff-only origin main
  "$APP/.venv/bin/pip" install --quiet -e "$APP"
  (cd "$APP/web" && npm ci --silent && npm run build --silent)
  "$LAUNCHCTL" kickstart -k "$DOMAIN/com.lifeview.api"
  "$LAUNCHCTL" kickstart -k "$DOMAIN/com.lifeview.bot"
  wait_healthy
  say "shipped $(git -C "$APP" log -1 --format='%h %s')"
}

case "${1:-}" in
  doctor) cmd_doctor ;;
  setup) cmd_setup ;;
  render) render "${2:?usage: deploy.sh render DIR}" && say "rendered into $2" ;;
  cutover) cmd_cutover ;;
  rollback) cmd_rollback ;;
  ship) cmd_ship ;;
  *) sed -n '2,21p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
