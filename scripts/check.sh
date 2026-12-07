#!/bin/bash
# Every automated check this repo has, in one command -- the same one CI runs
# (.github/workflows/check.yml).
#
#   scripts/check.sh            lint + types + all pytest + web build check (~3 min)
#   scripts/check.sh --e2e      also the Playwright suite (MSW-mocked; slow, darwin snapshots)
#   scripts/check.sh --e2e-quick  ... but only its chromium + mobile projects (ticket 159). For
#                               iterating; not what a change is accepted on.
#
# This is the static half. `scripts/verify-all` is the whole gate: it runs this
# with --e2e, then every journey against a real instance (ticket 156).
#
# ⚠️ Ticket 78: the e2e suite sat at 29 failures long enough for three real
# bugs to ship behind it, and until 2026-11-01 ruff had never been run at
# all -- 8 violations, and a timezone rule the config assumed was on. A check
# nothing runs is not a check.
#
# Never builds into web/dist: the live launchd API serves that directory out
# of this checkout. `tsc -b` type-checks without touching it.
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON="${PYTHON:-.venv/bin/python}"
step() { printf '\n== %s\n' "$*"; }

step "ruff (lint, incl. DTZ timezone and T20 print rules)"
"$PYTHON" -m ruff check .

step "pytest (unit, API, contract, property checks)"
"$PYTHON" -m pytest -q -p no:cacheprovider

step "web: tsc"
(cd web && npx tsc -b)

step "web: oxlint"
(cd web && npx oxlint)

# Commit messages are scanned only for what is not yet on the local `main`: the
# work being checked. The older ones are ticket 121's, and its push grilling
# runs `privacy_scan.py --upstream origin/main` itself (ticket 156 D4).
if db="$("$PYTHON" scripts/privacy_scan.py --print-db)"; then
  step "privacy scan (reads private names from $db; commit messages not yet on main)"
  "$PYTHON" scripts/privacy_scan.py --db "$db" --upstream main
else
  step "privacy scan skipped: no database at $db (CI has none -- run it locally before pushing)"
fi

case "${1:-}" in
  --e2e)
    step "web: Playwright e2e"
    scripts/run-e2e
    ;;
  --e2e-quick)
    step "web: Playwright e2e, chromium + mobile only (NOT the acceptance run)"
    scripts/run-e2e --quick
    ;;
  "") ;;
  *) echo "usage: scripts/check.sh [--e2e | --e2e-quick]" >&2; exit 2 ;;
esac

printf '\nall checks passed\n'
