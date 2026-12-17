#!/usr/bin/env bash
# Freeze the task list. STATUS: UNTESTED.
# Writes tasks.lock: a sha256 for every task file. run_trials.sh --final
# refuses to run if any task file changed (PLAN.md: the list is frozen before
# the final runs). Tokens are excluded because they are regenerated per clone.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
find tasks -type f ! -name '*_token' ! -name token ! -path '*/__pycache__/*' -print0 \
  | LC_ALL=C sort -z | xargs -0 sha256sum > tasks.lock
echo "wrote tasks.lock ($(wc -l < tasks.lock) files). Commit it, then do not edit tasks/."
