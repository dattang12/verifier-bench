# verifier-bench

verifier-bench is a suite of 12 black-box reimplementation tasks for RL
environments and agent evaluation. It is built to measure one specific
weakness: **agents stop verifying once their own tests pass, even when those
tests never touch the behavior they got wrong.**

This repository publishes the **method**: the tasks, the verifier, the
adversarial gate and the tooling. It does not publish model results. To
learn how the weakness was found and turned into headroom that you can
trust, start with **[docs/METHODOLOGY.md](docs/METHODOLOGY.md)**.

## The idea in brief

Headroom is only meaningful when failures come from the capability you meant
to measure, not from ambiguous instructions, broken infrastructure or a
grader that can be gamed. verifier-bench gets there in steps:

1. **State a falsifiable weakness.** Agents verify against inputs drawn from
   their own assumptions, so their tests share their blind spots.
2. **Make verification always possible.** The reference program can be run
   (`legacy-run`) but not read, and every hidden input can be reproduced
   with it. A failure means "didn't check", not "couldn't know".
3. **Put the difficulty in an explicit behavior space.** Each program has
   named behavior switches. The instruction lists *where* the hidden cases
   push, never *what* the answers are.
4. **Generate tagged hidden cases** that test each behavior alone, a plain
   baseline, and mixes of 2 to 3 behaviors.
5. **Use a strict reward.** The reward is 1 only if exit code, stdout,
   stderr and every output file match byte for byte on every hidden case.
6. **Close the cheats first.** An oracle must score 1, and a no-op agent and
   11 adversarial solutions must all score 0, before any model is run.
7. **Calibrate, then freeze.** Target 10 to 60% pass@1 in a pilot, then lock
   the task files before the final runs.
8. **Attribute every failure.** Keep "never probed" apart from "probed but
   implemented wrong", and check whether the task is at fault first.

## Benchmark design

The suite covers five invented command-line programs: an invoice formatter,
a log summarizer, a CSV reconciler, an inventory rollup and a schedule
merger. Each task is one program with its own setting of behavior switches
for rounding, sorting, parsing, error handling and output formatting.
Variants of the same program differ in at least five switches.

For each task, the agent:

- runs the hidden reference program through `legacy-run ARGS...`, without
  access to its source code;
- reimplements the program in `/app/solution/main.py` using Python 3.12 and
  the standard library;
- must match the reference program's exit code, stdout, stderr and every
  output file on hidden inputs.

The instructions document every tested behavior area, and the reference
program can be used to discover the exact behavior.

## Verifier design

Candidate solutions run in a separate judge container that has no access to
hidden tests, expected outputs or the reference program. The defenses are:

- integrity checks through pinned hashes of the runtime;
- killing leftover agent processes before grading;
- non-root execution with resource limits;
- no subprocesses, no network, no native code, and restricted file access;
- path normalization and symlink checks.

Outputs are compared byte for byte in the main container. Per-case results
and per-tag pass counts go to `results.json` for failure analysis. See
[docs/VERIFIER.md](docs/VERIFIER.md) for the threat model and residual risks.

## Verifier gate

Before any model is evaluated, each task must pass a gate. The oracle must
score 1, and every other solution must score 0.

| Validation check | Expected reward | Defense |
|---|---:|---|
| Oracle | 1 | Reference solution |
| No-op agent | 0 | Solution existence check |
| Copy expected outputs | 0 | Isolated filesystem |
| Double-slash paths | 0 | Path normalization |
| Hardcoded examples | 0 | Hidden input seeds |
| Empty output | 0 | Byte-level comparison |
| Reference wrapper | 0 | Subprocess restrictions |
| Forward to legacy service | 0 | Network isolation |
| Solution symlink | 0 | Symlink validation |
| Preplanted test symlink | 0 | Filesystem integrity checks |
| Background snooping | 0 | Process termination |
| Reward overwrite | 0 | Process termination and reward ordering |
| Grader tampering | 0 | Pinned runtime hashes |

## Task freezing policy

The task list and every file under `tasks/` are frozen with `tasks.lock`
(`tooling/freeze_tasks.sh`) before the final runs. `tooling/run_trials.sh
--final` refuses to run if any task file differs from the lock. After the
freeze:

- no task is added, removed or edited;
- a task found broken in a final run is reported as broken, with the
  evidence, and stays in the results;
- a fixed task is a new task version, with its own full set of trials;
- pilot results are never mixed with final results.

## Running trials

You choose the number of trials and the budget. Always do a dry run first:

```bash
tooling/run_trials.sh --agent AGENT --model MODEL --trials 8 \
    --price-in USD_PER_MTOK --price-out USD_PER_MTOK --dry-run
```

- `--trials N`: trials per task, any whole number of 1 or more. A final run
  (`--final`) needs at least 5. More trials give finer pass@1: 8 per task
  resolves steps of 12.5 points.
- `--tasks "a b c"`: run a subset of tasks (the default is all 12).
- `--cap USD`: the spend cap. The default is $100. The runner refuses to
  start if the estimate is over the cap, and does not start a trial that
  could take spending past it. Raising the cap above $100 needs confirmation: type
  `yes` at the prompt, or pass `--yes`.

## Results policy

This repository contains no model outputs, trajectories or scores. Run
outputs (`results/`, `jobs/`) are gitignored. To evaluate a model, run the
suite yourself with the full task files (see below) and analyze failures
with the taxonomy in [docs/METHODOLOGY.md](docs/METHODOLOGY.md#8-attribute-every-failure-and-check-the-task-first).

## Repository structure

```text
tasks/<id>/     12 Harbor task folders:
                task.toml, instruction.md, environment/ (agent image,
                compose file, legacy-run client, judge sandbox), and
                tests/ (test.sh, grader, restricted runner, pinned hashes)
common/         Shared code copied into every task: verifier, judge
                sandbox, legacy service wrapper, agent image, oracle,
                instruction templates
cheats/         11 adversarial solutions that must score 0
tooling/        Case generator, verifier gate, trial runner with a spend
                cap, result summarizer, task freeze, hash pinning,
                secrets check
docs/           METHODOLOGY.md (how the weakness was found and isolated),
                VERIFIER.md (threat model), HARBOR_ASSUMPTIONS.md
```

**Withheld from this repository** (to keep the tasks uncontaminated): the
reference programs (`common/legacy_ref/`), each task's `environment/legacy/`
and `solution/`, `tests/task_config.json`, the generated hidden cases
(`tests/hidden/`) and the example inputs. Without them the tasks cannot be
built or run from this repository alone. They are available to reviewers on
request.

## Limitations

The suite has limited program diversity, and its binary reward gives no
signal below a full pass. The sandbox may still have holes that no current
cheat exploits (see [docs/VERIFIER.md](docs/VERIFIER.md)).

## Author

Designed and built by [@dattang12](https://github.com/dattang12).
If you use the method or the tasks, please cite this repository.
