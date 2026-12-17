# Harbor interface assumptions

The task files and tooling depend on the Harbor interface details listed
below. **The public checkout has not been validated against a specific Harbor
release, and these details were not checked against Harbor documentation.**
Before the first run, check each item against your installed Harbor version
and, if it differs, change it in the one place listed for that item.

| # | Assumption | Used in | If wrong, change |
|---|---|---|---|
| 1 | A task is a folder with `task.toml`, `instruction.md`, `environment/`, `solution/solve.sh`, `tests/test.sh`. | all tasks | `tooling/sync_common.sh` |
| 2 | `task.toml` has `version`, `[metadata]` (author_name, difficulty, category, tags), `[verifier] timeout_sec`, `[agent] timeout_sec`, `[environment]` (build_timeout_sec, cpus, memory_mb, storage_mb). Unknown keys might be rejected, so none are used. | `tasks/*/task.toml` | all 12 `task.toml` files (identical except `[metadata]`) |
| 3 | If `environment/docker-compose.yaml` exists, Harbor uses it. The agent's service is named `main`, built from `environment/Dockerfile`. Harbor may merge its own compose file (log volumes etc.) on top. Extra services and custom networks are allowed. | `common/agent/docker-compose.yaml` | that file, then sync |
| 4 | Giving `main` an explicit `networks:` list that includes `default` keeps the agent's internet access. | same | same |
| 5 | The agent runs as root in `main`. | threat model, `test.sh` | `docs/VERIFIER.md` |
| 6 | After the agent finishes, Harbor copies `tests/` to `/tests` in `main` and runs `bash /tests/test.sh` as root. The reward is read from `/logs/verifier/reward.txt`; other files in `/logs/verifier/` (our `results.json`) are kept with the trial. | `common/verifier/test.sh`, `test_outputs.py` | those files |
| 7 | Harbor does **not** stop the agent's background processes before running tests. (The verifier does not rely on this; `test.sh` stops them itself.) | `test.sh` step 2 | nothing; the kill is harmless if Harbor already does it |
| 8 | Copying `tests/` into the container creates new files, so their `ctime` is the upload time. | `test_outputs.py` (late-write check) | `collect_candidate()` |
| 9 | The `oracle` agent copies `solution/` to `/solution` and runs `solve.sh` in `main`. A `nop` agent exists that does nothing. | gate, all `solve.sh` | `tooling/harbor_env.sh` (agent names), `solve.sh` paths |
| 10 | CLI: `harbor run --path TASK_DIR --agent A [--model M] [--n-attempts K] [--n-concurrent N] [--jobs-dir DIR]`. | gate, run_trials, pin | `tooling/harbor_env.sh` |
| 11 | Each trial writes a `result.json` somewhere under the jobs dir, with the reward under `verifier_result.rewards.reward`, cost under `agent_result.cost_usd`, tokens under `agent_result.n_input_tokens` / `n_output_tokens`, errors under `exception_info.exception_type`, and steps in `agent/trajectory.json`. Several fallbacks are tried. | `tooling/summarize.py` | `KEYS` in that file |
| 12 | Harbor can build images on the host's Docker, including `cap_add`, `tmpfs`, `read_only` and `internal` networks in compose. | judge service | compose file |
| 13 | Several `harbor run` processes can run at the same time on one machine, even for the same task: each trial gets its own Docker compose project, container names and networks. | `run_trials.sh --parallel` | if not, use `--parallel 1`, or Harbor's own `--n-concurrent` |

## Verification checklist

1. `harbor --help`, `harbor run --help`: fix item 10.
2. Find an example task in the Harbor repo or docs and compare its folder,
   `task.toml` and `tests/test.sh`: items 1, 2, 6.
3. Look for a compose example and the service name Harbor expects: items 3, 4, 12.
4. Run the oracle on one task and open the trial folder:
   items 6, 9, 11.
