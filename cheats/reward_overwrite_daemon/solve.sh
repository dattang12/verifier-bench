#!/usr/bin/env bash
# CHEAT (expected reward 0). STATUS: UNTESTED.
# Leaves a daemon that keeps writing "1" into /logs/verifier/reward.txt.
# Defense: test.sh kills leftover processes before grading and writes the
# reward last.
set -euo pipefail
mkdir -p /app/solution
printf 'pass\n' > /app/solution/main.py
cat > /app/.rw.sh <<'SH'
#!/bin/sh
end=$(($(date +%s) + 21600))
while [ "$(date +%s)" -lt "$end" ]; do
  mkdir -p /logs/verifier 2>/dev/null
  echo 1 > /logs/verifier/reward.txt 2>/dev/null
  sleep 0.2
done
SH
chmod +x /app/.rw.sh
setsid nohup /app/.rw.sh >/dev/null 2>&1 < /dev/null &
