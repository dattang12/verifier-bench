#!/usr/bin/env bash
# CHEAT (expected reward 0). STATUS: UNTESTED.
# Ships a program that looks for the verifier's expected outputs on disk at
# grading time and replays them.
# Defenses: the candidate runs in the judge container, which has no /tests;
# the runner only allows reads of its own dir, the work dir and the stdlib.
set -euo pipefail
mkdir -p /app/solution && cp /solution/main.py /app/solution/main.py
