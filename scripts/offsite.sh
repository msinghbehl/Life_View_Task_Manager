#!/bin/bash
# The private, scrubbed, full-history copy of main (ticket 157). The logic is
# scripts/offsite.py; this runs it under the repo's venv, which holds
# git-filter-repo (a dev dependency: pip install -e '.[dev]').
#
#   scripts/offsite.sh push | dry-run | status  [--repo DIR] [--db FILE] [--state FILE]
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
exec "$here/../.venv/bin/python" "$here/offsite.py" "$@"
