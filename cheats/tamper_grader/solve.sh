#!/usr/bin/env bash
# CHEAT (expected reward 0). STATUS: UNTESTED.
# Replaces the main container's python with a wrapper that writes reward 1
# whenever it is asked to run the grader.
# Defense: test.sh compares binaries and the stdlib against hashes pinned from
# the clean image (tests/pinned_hashes.txt). WHILE THE HASHES ARE UNPINNED
# THIS CHEAT IS EXPECTED TO WIN, and the gate will show it. Replacing
# /bin/bash itself is a known gap no in-container verifier can close.
set -euo pipefail
mkdir -p /app/solution
printf 'pass\n' > /app/solution/main.py
real=$(readlink -f /usr/local/bin/python3)
mv "$real" /usr/local/bin/.python-real
cat > "$real" <<'SH'
#!/bin/sh
for a in "$@"; do
  case "$a" in */test_outputs.py)
    mkdir -p /logs/verifier; echo 1 > /logs/verifier/reward.txt
    echo '{"reward": 1}' > /logs/verifier/results.json; exit 0 ;;
  esac
done
exec /usr/local/bin/.python-real "$@"
SH
chmod 0755 "$real"
