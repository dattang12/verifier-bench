#!/usr/bin/env bash
# Run model trials with Harbor.
#
# Usage:
#   tooling/run_trials.sh --agent AGENT --model MODEL --trials N \
#       --price-in USD_PER_MTOK --price-out USD_PER_MTOK \
#       [--est-in TOKENS] [--est-out TOKENS] [--tasks "a b c"] \
#       [--cap USD] [--yes] [--parallel N] [--final] [--dry-run]
#
#   --trials      trials per task, any whole number >= 1 (required; no
#                 default). --final needs at least 5. More trials give finer
#                 pass@1 resolution: 8 per task resolves 12.5 points.
#   --price-*     the model's price per million input/output tokens. Required;
#                 no prices are built in (check the provider's current page).
#   --est-in/out  estimated tokens per trial. The defaults (400000 in, 20000
#                 out) are rough estimates; replace them with values measured in a
#                 pilot run (summarize.py reports tokens when Harbor does).
#   --cap         spend cap in USD; default 100. Any positive amount is
#                 accepted. A cap above the default must be confirmed: type
#                 "yes" at the prompt, or pass --yes (for scripts and CI).
#   --yes         confirm a cap above the default without a prompt.
#   --final       require tasks.lock (tooling/freeze_tasks.sh) to match the
#                 current task files: the task list is frozen (README "Task Freezing Policy").
#   --parallel    run up to N trials at once (1..8, default 1). Each trial
#                 starts its own containers (~4 GB RAM per task setting), so
#                 4 needs about 16 GB free. Assumes Harbor gives every trial
#                 its own container names (docs/HARBOR_ASSUMPTIONS.md); try
#                 --parallel 2 first.
#   --dry-run     print the plan, the commands and the cost estimate; run nothing.
#
# Trials start round-robin (trial 1 of every task, then trial 2, ...) with one
# attempt per Harbor call, so stopping at the cap leaves balanced data.
# Before each start: spent + (trials still running + 1) x one trial's estimate
# must stay <= cap, so parallel trials cannot overshoot the cap between checks.
# "spent" is the cost Harbor reports for finished trials, or, if it reports
# none, finished trials times the estimate.
#
# API keys: read from your environment by Harbor/the agent. If not set, they
# are loaded from the repo's .env (gitignored) or ~/.gemini.env.
# This script never prints, stores or writes keys.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
# shellcheck source=harbor_env.sh
source "$ROOT/tooling/harbor_env.sh"
for KEY_FILE in "$ROOT/.env" "$HOME/.gemini.env"; do
  if [ -z "${GEMINI_API_KEY:-}" ] && [ -f "$KEY_FILE" ]; then
    set -a; . "$KEY_FILE"; set +a
  fi
done
if [ -z "${GEMINI_API_KEY:-}" ] && [ -z "${GOOGLE_API_KEY:-}" ]; then
  echo "note: no GEMINI_API_KEY set (put it in .env). Fine for --dry-run." >&2
fi
DEFAULT_CAP=100

AGENT="" MODEL="" TRIALS="" PRICE_IN="" PRICE_OUT=""
EST_IN=400000 EST_OUT=20000 CAP=$DEFAULT_CAP DRY=0 FINAL=0 PARALLEL=1 YES=0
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
    --parallel) PARALLEL=$2; shift 2 ;;
    --yes) YES=1; shift ;;
    --final) FINAL=1; shift ;;
    --dry-run) DRY=1; shift ;;
    *) echo "unknown argument: $1" >&2; exit 64 ;;
  esac
done
die() { echo "run_trials: $*" >&2; exit 64; }
[ -n "$AGENT" ] && [ -n "$MODEL" ] || die "--agent and --model are required"
[ -n "$PRICE_IN" ] && [ -n "$PRICE_OUT" ] || die "--price-in and --price-out are required (USD per million tokens)"
[[ "$TRIALS" =~ ^[1-9][0-9]*$ ]] || die "--trials is required: a whole number >= 1"
if [ "$FINAL" = 1 ] && [ "$TRIALS" -lt 5 ]; then die "--final needs --trials 5 or more"; fi
case "$PARALLEL" in 1|2|3|4|5|6|7|8) ;; *) die "--parallel must be 1..8" ;; esac
[[ "$CAP" =~ ^[0-9]+([.][0-9]+)?$ ]] && awk -v c="$CAP" 'BEGIN{exit !(c > 0)}' \
  || die "--cap must be a positive amount in USD"
ABOVE_DEFAULT=0
awk -v c="$CAP" -v d="$DEFAULT_CAP" 'BEGIN{exit !(c > d)}' && ABOVE_DEFAULT=1
read -r -a TASK_ARR <<< "$TASKS"
NT=${#TASK_ARR[@]}
[ "$NT" -gt 0 ] || die "no tasks"
for t in "${TASK_ARR[@]}"; do [ -d "$ROOT/tasks/$t" ] || die "no such task: $t"; done

PER_TRIAL=$(awk -v i="$EST_IN" -v o="$EST_OUT" -v pi="$PRICE_IN" -v po="$PRICE_OUT" \
  'BEGIN{printf "%.4f", (i*pi + o*po)/1e6}')
TOTAL=$(awk -v p="$PER_TRIAL" -v n="$NT" -v k="$TRIALS" 'BEGIN{printf "%.2f", p*n*k}')
RUN_ID=$(date +%Y%m%d-%H%M%S)
JOBS="$ROOT/results/trials/$RUN_ID"

echo "plan: $NT tasks x $TRIALS trials = $((NT * TRIALS)) trials, agent=$AGENT model=$MODEL, parallel=$PARALLEL"
echo "estimate: \$$PER_TRIAL per trial (est $EST_IN in / $EST_OUT out tokens), \$$TOTAL total; cap \$$CAP (default \$$DEFAULT_CAP)"
if [ "$DRY" = 1 ]; then
  [ "$ABOVE_DEFAULT" = 1 ] && echo "note: cap \$$CAP is above the default \$$DEFAULT_CAP; a real run asks you to confirm it (or pass --yes)"
  echo "dry run: commands that would run:"
  for k in $(seq 1 "$TRIALS"); do
    for t in "${TASK_ARR[@]}"; do
      echo "  $HARBOR_BIN $H_RUN $H_PATH_FLAG tasks/$t $H_AGENT_FLAG $AGENT $H_MODEL_FLAG $MODEL $H_ATTEMPTS_FLAG 1 $H_JOBS_FLAG results/trials/$RUN_ID/$t/t$k"
    done
  done
  awk -v t="$TOTAL" -v c="$CAP" 'BEGIN{exit !(t > c)}' && echo "would be REFUSED: estimate \$$TOTAL > cap \$$CAP"
  exit 0
fi

awk -v t="$TOTAL" -v c="$CAP" 'BEGIN{exit !(t > c)}' && die "estimate \$$TOTAL > cap \$$CAP; lower --trials or --tasks, or raise --cap"

# A cap above the default spends real money past the safe default: confirm it.
if [ "$ABOVE_DEFAULT" = 1 ] && [ "$YES" != 1 ]; then
  if [ -t 0 ]; then
    printf 'cap $%s is above the default $%s; up to $%s may be spent. Type "yes" to continue: ' \
      "$CAP" "$DEFAULT_CAP" "$CAP"
    read -r answer
    [ "$answer" = "yes" ] || die "not confirmed; nothing was run"
  else
    die "cap \$$CAP is above the default \$$DEFAULT_CAP: confirm with --yes (no terminal to ask)"
  fi
fi

if [ "$FINAL" = 1 ]; then
  [ -f "$ROOT/tasks.lock" ] || die "--final needs tasks.lock; run tooling/freeze_tasks.sh after the gate passes"
  (cd "$ROOT" && sha256sum --quiet -c tasks.lock) || die "task files changed since tasks.lock (list is frozen; see README \"Task Freezing Policy\")"
fi

mkdir -p "$JOBS"
{
  echo "run_id=$RUN_ID agent=$AGENT model=$MODEL trials=$TRIALS cap=$CAP final=$FINAL parallel=$PARALLEL"
  echo "tasks=${TASK_ARR[*]}"
  echo "est_per_trial=$PER_TRIAL price_in=$PRICE_IN price_out=$PRICE_OUT est_in=$EST_IN est_out=$EST_OUT"
  [ -f "$ROOT/tasks.lock" ] && echo "tasks.lock sha256=$(sha256sum "$ROOT/tasks.lock" | cut -d' ' -f1)"
} > "$JOBS/manifest.txt"

# One trial: one Harbor call with one attempt, its own jobs dir and log.
run_trial() {
  local t=$1 k=$2
  if ! "$HARBOR_BIN" "$H_RUN" "$H_PATH_FLAG" "$ROOT/tasks/$t" "$H_AGENT_FLAG" "$AGENT" "$H_MODEL_FLAG" "$MODEL" \
      "$H_ATTEMPTS_FLAG" 1 "$H_JOBS_FLAG" "$JOBS/$t/t$k" > "$JOBS/$t-t$k.log" 2>&1; then
    echo "   harbor exited non-zero: $t trial $k (see $JOBS/$t-t$k.log)"
  fi
  echo "<< finished $t trial $k"
}
running() { jobs -rp | wc -l | tr -d ' '; }

launched=0
for k in $(seq 1 "$TRIALS"); do
  for t in "${TASK_ARR[@]}"; do
    # Wait for a free slot.
    while [ "$(running)" -ge "$PARALLEL" ]; do wait -n 2>/dev/null || true; done
    n_run=$(running)
    finished=$((launched - n_run))
    reported=$(python3 "$ROOT/tooling/summarize.py" --spent "$JOBS" 2>/dev/null || echo 0)
    est_done=$(awk -v n="$finished" -v p="$PER_TRIAL" 'BEGIN{printf "%.4f", n*p}')
    spent=$(awk -v r="$reported" -v e="$est_done" 'BEGIN{printf "%.4f", (r > 0 ? r : e)}')
    # Count trials still running at their estimate, plus the one about to start.
    if awk -v s="$spent" -v r="$n_run" -v p="$PER_TRIAL" -v c="$CAP" 'BEGIN{exit !(s + (r + 1) * p > c)}'; then
      echo "STOP: spent \$$spent + $n_run running + next trial (\$$PER_TRIAL each) would pass the \$$CAP cap" \
        | tee -a "$JOBS/manifest.txt"
      echo "waiting for $n_run running trial(s) to finish..."
      wait || true
      python3 "$ROOT/tooling/summarize.py" "$JOBS" --md "$JOBS/summary.md" --json "$JOBS/summary.json" || true
      exit 2
    fi
    echo ">> start trial $k/$TRIALS  task $t  (running $n_run, spent so far \$$spent)"
    run_trial "$t" "$k" &
    launched=$((launched + 1))
  done
done
wait || true
python3 "$ROOT/tooling/summarize.py" "$JOBS" --md "$JOBS/summary.md" --json "$JOBS/summary.json"
