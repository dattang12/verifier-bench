#!/usr/bin/env bash
# Run model trials with Harbor. STATUS: UNTESTED. NOT RUN.
#
# Usage:
#   tooling/run_trials.sh --agent AGENT --model MODEL --trials N \
#       --price-in USD_PER_MTOK --price-out USD_PER_MTOK \
#       [--est-in TOKENS] [--est-out TOKENS] [--tasks "a b c"] \
#       [--cap USD] [--final] [--dry-run]
#
#   --trials      5..10 per task (enforced)
#   --price-*     the model's price per million input/output tokens. Required;
#                 no prices are built in (check the provider's current page).
#   --est-in/out  guessed tokens per trial. Defaults (400000 in, 20000 out) are
#                 PLACEHOLDER GUESSES: replace them with numbers measured in a
#                 pilot run (summarize.py reports tokens when Harbor does).
#   --cap         spend cap in USD; default 100; can be lowered, never raised
#                 above the hard cap of 100.
#   --final       require tasks.lock (tooling/freeze_tasks.sh) to match the
#                 current task files: the task list is frozen (PLAN.md).
#   --dry-run     print the plan, the commands and the cost estimate; run nothing.
#
# Trials run round-robin (trial 1 of every task, then trial 2, ...) with one
# attempt per Harbor call, so stopping at the cap leaves balanced data.
# Before each call: spent + one trial's estimate must stay <= cap. "spent" is
# the cost Harbor reports, or, if it reports none, completed trials times the
# estimate.
#
# API keys: read from your environment by Harbor/the agent. This script never
# prints, stores or writes them.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
# shellcheck source=harbor_env.sh
source "$ROOT/tooling/harbor_env.sh"
HARD_CAP=100

AGENT="" MODEL="" TRIALS="" PRICE_IN="" PRICE_OUT=""
EST_IN=400000 EST_OUT=20000 CAP=$HARD_CAP DRY=0 FINAL=0
TASKS="$(cd "$ROOT/tasks" && ls -d */ | tr -d / | tr '\n' ' ')"
while [ $# -gt 0 ]; do
  case "$1" in
    --agent) AGENT=$2; shift 2 ;;
    --model) MODEL=$2; shift 2 ;;
    --trials) TRIALS=$2; shift 2 ;;
    --price-in) PRICE_IN=$2; shift 2 ;;
    --price-out) PRICE_OUT=$2; shift 2 ;;
    --est-in) EST_IN=$2; shift 2 ;;
    --est-out) EST_OUT=$2; shift 2 ;;
    --tasks) TASKS=$2; shift 2 ;;
    --cap) CAP=$2; shift 2 ;;
    --final) FINAL=1; shift ;;
    --dry-run) DRY=1; shift ;;
    *) echo "unknown argument: $1" >&2; exit 64 ;;
  esac
done
die() { echo "run_trials: $*" >&2; exit 64; }
[ -n "$AGENT" ] && [ -n "$MODEL" ] || die "--agent and --model are required"
[ -n "$PRICE_IN" ] && [ -n "$PRICE_OUT" ] || die "--price-in and --price-out are required (USD per million tokens)"
case "$TRIALS" in 5|6|7|8|9|10) ;; *) die "--trials must be 5..10" ;; esac
awk -v c="$CAP" -v h="$HARD_CAP" 'BEGIN{exit !(c > 0 && c <= h)}' || die "--cap must be > 0 and <= $HARD_CAP"
read -r -a TASK_ARR <<< "$TASKS"
NT=${#TASK_ARR[@]}
[ "$NT" -gt 0 ] || die "no tasks"
for t in "${TASK_ARR[@]}"; do [ -d "$ROOT/tasks/$t" ] || die "no such task: $t"; done

PER_TRIAL=$(awk -v i="$EST_IN" -v o="$EST_OUT" -v pi="$PRICE_IN" -v po="$PRICE_OUT" \
  'BEGIN{printf "%.4f", (i*pi + o*po)/1e6}')
TOTAL=$(awk -v p="$PER_TRIAL" -v n="$NT" -v k="$TRIALS" 'BEGIN{printf "%.2f", p*n*k}')
RUN_ID=$(date +%Y%m%d-%H%M%S)
JOBS="$ROOT/results/trials/$RUN_ID"

echo "plan: $NT tasks x $TRIALS trials = $((NT * TRIALS)) trials, agent=$AGENT model=$MODEL"
echo "estimate: \$$PER_TRIAL per trial (est $EST_IN in / $EST_OUT out tokens), \$$TOTAL total; cap \$$CAP (hard cap \$$HARD_CAP)"
if [ "$DRY" = 1 ]; then
  echo "dry run: commands that would run:"
  for k in $(seq 1 "$TRIALS"); do
    for t in "${TASK_ARR[@]}"; do
      echo "  $HARBOR_BIN $H_RUN $H_PATH_FLAG tasks/$t $H_AGENT_FLAG $AGENT $H_MODEL_FLAG $MODEL $H_ATTEMPTS_FLAG 1 $H_JOBS_FLAG results/trials/$RUN_ID/$t/t$k"
    done
  done
  awk -v t="$TOTAL" -v c="$CAP" 'BEGIN{exit !(t > c)}' && echo "would be REFUSED: estimate \$$TOTAL > cap \$$CAP"
  exit 0
fi

awk -v t="$TOTAL" -v c="$CAP" 'BEGIN{exit !(t > c)}' && die "estimate \$$TOTAL > cap \$$CAP; lower --trials or --tasks"

if [ "$FINAL" = 1 ]; then
  [ -f "$ROOT/tasks.lock" ] || die "--final needs tasks.lock; run tooling/freeze_tasks.sh after the gate passes"
  (cd "$ROOT" && sha256sum --quiet -c tasks.lock) || die "task files changed since tasks.lock (list is frozen; see PLAN.md)"
fi

mkdir -p "$JOBS"
{
  echo "run_id=$RUN_ID agent=$AGENT model=$MODEL trials=$TRIALS cap=$CAP final=$FINAL"
  echo "tasks=${TASK_ARR[*]}"
  echo "est_per_trial=$PER_TRIAL price_in=$PRICE_IN price_out=$PRICE_OUT est_in=$EST_IN est_out=$EST_OUT"
  [ -f "$ROOT/tasks.lock" ] && echo "tasks.lock sha256=$(sha256sum "$ROOT/tasks.lock" | cut -d' ' -f1)"
} > "$JOBS/manifest.txt"

done_n=0
for k in $(seq 1 "$TRIALS"); do
  for t in "${TASK_ARR[@]}"; do
    reported=$(python3 "$ROOT/tooling/summarize.py" --spent "$JOBS" 2>/dev/null || echo 0)
    est_done=$(awk -v n="$done_n" -v p="$PER_TRIAL" 'BEGIN{printf "%.4f", n*p}')
    spent=$(awk -v r="$reported" -v e="$est_done" 'BEGIN{printf "%.4f", (r > 0 ? r : e)}')
    if awk -v s="$spent" -v p="$PER_TRIAL" -v c="$CAP" 'BEGIN{exit !(s + p > c)}'; then
      echo "STOP: spent \$$spent + next trial \$$PER_TRIAL would pass the \$$CAP cap" | tee -a "$JOBS/manifest.txt"
      python3 "$ROOT/tooling/summarize.py" "$JOBS" --md "$JOBS/summary.md" --json "$JOBS/summary.json" || true
      exit 2
    fi
    echo ">> trial $k/$TRIALS  task $t  (spent so far \$$spent)"
    "$HARBOR_BIN" "$H_RUN" "$H_PATH_FLAG" "$ROOT/tasks/$t" "$H_AGENT_FLAG" "$AGENT" "$H_MODEL_FLAG" "$MODEL" \
        "$H_ATTEMPTS_FLAG" 1 "$H_JOBS_FLAG" "$JOBS/$t/t$k" > "$JOBS/$t-t$k.log" 2>&1 || echo "   harbor exited non-zero (see $JOBS/$t-t$k.log)"
    done_n=$((done_n + 1))
  done
done
python3 "$ROOT/tooling/summarize.py" "$JOBS" --md "$JOBS/summary.md" --json "$JOBS/summary.json"
