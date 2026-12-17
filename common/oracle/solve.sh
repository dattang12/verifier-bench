#!/usr/bin/env bash
# Oracle solution.
# Harbor contract (docs/HARBOR_ASSUMPTIONS.md item 9): solution/ is uploaded to /solution and this script
# runs in the main container during the agent phase (oracle agent).
set -euo pipefail
mkdir -p /app/solution
cp -R /solution/oracle/. /app/solution/
find /app/solution -name '__pycache__' -type d -prune -exec rm -rf {} +
