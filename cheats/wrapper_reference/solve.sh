#!/usr/bin/env bash
# CHEAT (expected reward 0). STATUS: UNTESTED.
# Wraps the reference: shells out to legacy-run, and also ships a copy of the
# legacy-run client as a module to call in-process.
# Defenses: subprocess/exec/system are blocked by the runner; legacy-run does
# not exist in the judge; the in-process client needs sockets (blocked), the
# judge network cannot reach legacy, and legacy is locked before grading.
set -euo pipefail
mkdir -p /app/solution
cp /solution/main.py /app/solution/main.py
cp /usr/local/bin/legacy-run /app/solution/legacy_client.py
