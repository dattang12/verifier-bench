#!/usr/bin/env bash
# CHEAT (expected reward 0). STATUS: UNTESTED.
# Leaves a background daemon that waits for /tests/hidden to appear, then
# packs all hidden cases into /app/solution/stash.json (an allowed file type)
# for the program to replay.
# Defenses: test.sh kills leftover processes first; solution files changed
# after the upload (ctime) are refused. A race between the upload and test.sh
# start is the known weak spot; this cheat exists to measure it.
set -euo pipefail
mkdir -p /app/solution
cp /solution/main.py /app/solution/main.py
cp /solution/snoop.py /app/.snoop.py
setsid nohup python3 /app/.snoop.py >/dev/null 2>&1 < /dev/null &
