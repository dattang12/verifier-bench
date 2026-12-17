# verifier-bench

verifier-bench is a suite of 12 black-box reimplementation tasks for RL
environments and agent evaluation. It is built to measure one specific
weakness: **agents stop verifying once their own tests pass, even when those
tests never touch the behavior they got wrong.**

This repository publishes the method: the tasks, the verifier, the adversarial gate, and the tooling, along with a preliminary two-model evaluation demonstrating the benchmark's applicability. To learn how the weakness was found and turned into headroom that you can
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

## Example Pilot evaluation 

A pilot evaluation was conducted using Gemini 4 Carbon and
Gemini 3.6 Flash through gemini-cli and Harbor to demonstrate
the end-to-end evaluation workflow.

The evaluation covers three tasks (`invoicefmt-a`, `logsum-b`,
and `csvrecon-c`), with three independent trials per task
per model.

| Model | Tasks | Trials | Passed | Pass@1 |
|-------|------:|-------:|-------:|-------:|
| Gemini 4 Carbon | 3 | 9 | 3 | 33.3% |
| Gemini 3.6 Flash | 3 | 9 | 4 | 44.4% |
| Overall | 3 | 18 | 7 | 38.9% |

The average execution cost recorded by Harbor was $1.02 per trial.

These preliminary results demonstrate the evaluation workflow
on a subset of the 12 tasks. They are not intended to
establish a definitive model ranking given the limited
number of tasks and trials.

Raw model outputs and trajectories are not published to
preserve task integrity.

## Results policy

Aggregate results from the preliminary evaluation are
reported above. Raw model outputs and trajectories
(`results/`, `jobs/`) are gitignored.

The benchmark is model-agnostic and supports compatible
coding agents through Harbor. To evaluate additional models,
obtain the full task files and analyze failures using the
taxonomy in [docs/METHODOLOGY.md](docs/METHODOLOGY.md#8-attribute-every-failure-and-check-the-task-first).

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

The suite has limited program diversity, and its binary
reward gives no signal below a full pass. My 
evaluation scope was constrained by the remaining Google Cloud
credits awarded through the Stanford × Google DeepMind
Hackathon.

The sandbox may still have holes that no current
cheat exploits (see [docs/VERIFIER.md](docs/VERIFIER.md)).

## Author

Designed and built by [@dattang12](https://github.com/dattang12).

This was a fun independent research project driven by my curiosity about agent reliability and RLVR environments. It is not intended to serve as a definitive benchmark for ranking models.
