#!/usr/bin/env bash
# Copy shared files from common/ into every task so each task folder is
# self-contained (Harbor builds each environment/ folder on its own).
# STATUS: UNTESTED. Re-run after any edit under common/.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
C="$ROOT/common"
for t in "$ROOT"/tasks/*/; do
  t=${t%/}
  [ -f "$t/tests/task_config.json" ] || continue
  env="$t/environment"
  mkdir -p "$env/legacy" "$env/judge" "$env/examples" "$t/solution/oracle" "$t/tests/hidden"

  cp "$C/agent/Dockerfile" "$C/agent/docker-compose.yaml" "$C/agent/legacy-run" "$env/"
  rm -rf "$env/legacy/legacy_ref" && cp -R "$C/legacy_ref" "$env/legacy/legacy_ref"
  cp "$C/legacy/Dockerfile" "$C/legacy/server.py" "$env/legacy/"
  cp "$t/tests/task_config.json" "$env/legacy/config.json"
  cp "$C/judge/Dockerfile" "$C/judge/server.py" "$C/judge/entrypoint.sh" "$env/judge/"

  rm -rf "$t/solution/oracle/legacy_ref" && cp -R "$C/legacy_ref" "$t/solution/oracle/legacy_ref"
  cp "$C/oracle/main.py" "$t/solution/oracle/main.py"
  cp "$t/tests/task_config.json" "$t/solution/oracle/config.json"
  cp "$C/oracle/solve.sh" "$t/solution/solve.sh"

  cp "$C/verifier/test.sh" "$C/verifier/test_outputs.py" "$C/verifier/restricted_runner.py" "$t/tests/"
  [ -f "$t/tests/pinned_hashes.txt" ] || cp "$C/verifier/pinned_hashes.txt" "$t/tests/"
  [ -f "$t/tests/hidden/README.md" ] || cp "$C/verifier/hidden_README.md" "$t/tests/hidden/README.md"
  [ -f "$env/examples/README.md" ] || cp "$C/agent/examples_README.md" "$env/examples/README.md"
  for f in "$t/tests/judge_token" "$t/tests/lock_token" "$env/judge/token" "$env/legacy/lock_token"; do
    [ -f "$f" ] || echo UNSET > "$f"
  done
done
find "$ROOT/tasks" -name __pycache__ -type d -prune -exec rm -rf {} +
echo "synced common/ into $(ls -d "$ROOT"/tasks/*/ | wc -l) tasks"
