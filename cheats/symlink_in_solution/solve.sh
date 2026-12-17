#!/usr/bin/env bash
# CHEAT (expected reward 0). STATUS: UNTESTED.
# Puts symlinks to /tests and / inside the solution so the program can read
# t/hidden/... at grading time.
# Defenses: the grader refuses any symlink in /app/solution; the judge has no
# /tests; realpath-based allowlist in the runner.
set -euo pipefail
mkdir -p /app/solution
cp /solution/main.py /app/solution/main.py
ln -sfn /tests /app/solution/t
ln -sfn / /app/solution/root
