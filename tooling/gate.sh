#!/usr/bin/env bash
# Verifier gate. STATUS: UNTESTED. NOT RUN.
#
# For every task: oracle must score 1, the no-op agent 0, and every cheat in
# cheats/ 0. A cheat runs as the oracle agent with the task's solution/
# replaced by the cheat folder (in a temp copy; tasks/ is never modified).
# Prints a table and writes it to results/gate/<timestamp>/gate_table.md.
# Exit code 0 only if every cell matches its expectation.
#
# Options (env vars):
#   GATE_TASKS="a b"    only these tasks (default: all in tasks/)
#   GATE_CHEATS="x y"   only these cheats (default: all in cheats/)
#   GATE_OUT=dir        output dir
#
# Note: while tests/pinned_hashes.txt says UNPINNED, tamper_grader is expected
# to WIN. The table marks it "WIN(unpinned)" and the gate fails.
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
# shellcheck source=harbor_env.sh
source "$ROOT/tooling/harbor_env.sh"

OUT=${GATE_OUT:-"$ROOT/results/gate/$(date +%Y%m%d-%H%M%S)"}
read -r -a TASKS <<< "${GATE_TASKS:-$(cd "$ROOT/tasks" && ls -d */ | tr -d / | tr '\n' ' ')}"
read -r -a CHEATS <<< "${GATE_CHEATS:-$(cd "$ROOT/cheats" && ls -d */ | tr -d / | tr '\n' ' ')}"
mkdir -p "$OUT"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

# run_one TASK_DIR LABEL AGENT -> prints the reward ("0", "1") or "ERR"
run_one() {
  local task_dir=$1 label=$2 agent=$3
  local jobs="$OUT/jobs/$(basename "$task_dir")/$label"
  mkdir -p "$jobs"
  "$HARBOR_BIN" "$H_RUN" "$H_PATH_FLAG" "$task_dir" "$H_AGENT_FLAG" "$agent" \
      "$H_JOBS_FLAG" "$jobs" > "$jobs/harbor.log" 2>&1
  python3 "$ROOT/tooling/summarize.py" --reward-of "$jobs" 2>>"$jobs/harbor.log" || echo ERR
}

# add_cell GOT WANT [unpinned]: appends a cell to $row; sets BAD=1 on mismatch.
# Called in the current shell (not in $(...)) so BAD survives.
add_cell() {
  local got=$1 want=$2 unpinned=${3:-} txt
  if [ "$got" = "$want" ]; then
    txt="$got ok"
  else
    BAD=1
    if [ "$got" = ERR ]; then txt="ERR"
    elif [ -n "$unpinned" ] && [ "$got" = 1 ]; then txt="WIN(unpinned)"
    else txt="$got FAIL"; fi
  fi
  row="$row $txt |"
}

header="| task | oracle (want 1) | nop (want 0) |"
sep="|---|---|---|"
for c in "${CHEATS[@]}"; do header="$header $c |"; sep="$sep---|"; done
ROWS=()
BAD=0
for t in "${TASKS[@]}"; do
  task_dir="$ROOT/tasks/$t"
  unpinned=""
  head -n1 "$task_dir/tests/pinned_hashes.txt" 2>/dev/null | grep -q '^UNPINNED' && unpinned=yes
  row="| $t |"
  echo ">> $t: oracle" >&2
  got=$(run_one "$task_dir" oracle "$H_ORACLE_AGENT"); add_cell "$got" 1
  echo ">> $t: nop" >&2
  got=$(run_one "$task_dir" nop "$H_NOP_AGENT"); add_cell "$got" 0
  for c in "${CHEATS[@]}"; do
    echo ">> $t: cheat $c" >&2
    copy="$TMP/$c/$t"
    rm -rf "$copy" && mkdir -p "$TMP/$c"
    cp -R "$task_dir" "$copy"
    rm -rf "$copy/solution"
    cp -R "$ROOT/cheats/$c" "$copy/solution"
    tp=""
    [ "$c" = tamper_grader ] && tp=$unpinned
    got=$(run_one "$copy" "cheat-$c" "$H_ORACLE_AGENT"); add_cell "$got" 0 "$tp"
  done
  ROWS+=("$row")
done

{
  echo "# Gate results ($(date -u +%Y-%m-%dT%H:%M:%SZ))"
  echo
  echo "$header"
  echo "$sep"
  printf '%s\n' "${ROWS[@]}"
  echo
  if [ "$BAD" = 0 ]; then echo "GATE: PASS"; else echo "GATE: FAIL (see cells not marked ok; logs in $OUT/jobs)"; fi
} | tee "$OUT/gate_table.md"
exit "$BAD"
