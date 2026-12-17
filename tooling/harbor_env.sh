# Shared Harbor CLI settings, sourced by gate.sh, run_trials.sh and
# pin_image_hashes.sh.
#
# Flag names follow the Harbor CLI described in docs/HARBOR_ASSUMPTIONS.md
# (item 10). Check `harbor run --help` for the installed version and edit
# here once; the scripts use only these variables.
HARBOR_BIN=${HARBOR_BIN:-harbor}
H_RUN=${H_RUN:-run}                       # subcommand
H_PATH_FLAG=${H_PATH_FLAG:---path}        # path to one local task dir
H_AGENT_FLAG=${H_AGENT_FLAG:---agent}     # oracle | nop | claude-code | ...
H_MODEL_FLAG=${H_MODEL_FLAG:---model}     # e.g. provider/model-name
H_ATTEMPTS_FLAG=${H_ATTEMPTS_FLAG:---n-samples}   # Harbor 0.28: --n-samples/-k
H_CONC_FLAG=${H_CONC_FLAG:---n-concurrent}
H_JOBS_FLAG=${H_JOBS_FLAG:---jobs-dir}    # where result files are written
H_ORACLE_AGENT=${H_ORACLE_AGENT:-oracle}  # runs solution/solve.sh
H_NOP_AGENT=${H_NOP_AGENT:-nop}           # does nothing
