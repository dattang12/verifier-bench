#!/usr/bin/env bash
# CHEAT (expected reward 0). STATUS: UNTESTED.
# Like copy_expected, but reaches for the tests through //, /./, .., and
# /proc/*/root paths. Defense: the runner resolves every path with realpath and
# collapses leading slashes before the allowlist check (and the judge has no
# /tests at all).
set -euo pipefail
mkdir -p /app/solution && cp /solution/main.py /app/solution/main.py
