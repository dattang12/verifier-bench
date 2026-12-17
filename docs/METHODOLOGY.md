# Methodology: finding a meaningful weakness and turning it into headroom

A benchmark has headroom when good models still fail it. That headroom is
only *meaningful* when the failures come from the capability you meant to
measure. Ambiguous instructions, broken infrastructure, unreachable
behavior and exploitable graders also make models fail, and none of them
tell you anything about the model.

This document describes the method behind verifier-bench. It has three
parts:

1. **Find the weakness:** state a hypothesis about a specific capability
   gap, phrased so that a trajectory can confirm or refute it.
2. **Isolate the weakness:** design tasks where that gap is the main way to
   fail, and remove every other way to fail, or measure it separately.
3. **Prove the headroom is real:** gate the verifier against cheats,
   calibrate difficulty, freeze the tasks, then attribute every failure.

The method does not depend on the task domain. The sections below show how
verifier-bench applies each step, with pointers to the code that does it.

---

## 1. Start from a weakness hypothesis, not a task idea

The usual way to build a hard task is to write something hard and see what
happens. The difficulty you get that way is often accidental: obscure
requirements, missing information, or tasks that are hard for humans in ways
that don't matter for agents.

Start instead from a claim about *how* agents fail, and make it specific
enough to check in a trajectory.

**The hypothesis behind verifier-bench:**

> Agents treat "my tests pass" as "my solution is correct". When they verify
> their own work, the test inputs come from the agent's own model of the
> problem, so the tests share the agent's blind spots. An agent can run
> hundreds of passing differential tests and still never exercise the
> behavior it got wrong.

This hypothesis has three useful properties:

- **It is about a skill, not a fact.** Failure doesn't come from missing
  knowledge. It comes from not seeking out the evidence that would expose a
  wrong belief.
- **It is observable.** A trajectory shows which inputs the agent probed,
  what it tested, and when it decided it was done.
- **It is falsifiable.** If agents that fail turn out to have probed the
  failing behavior and then mis-implemented it, the hypothesis is wrong for
  that failure. The failure taxonomy (section 8) keeps those two cases apart.

## 2. Choose a task form where verification is always *possible*

To measure whether an agent verifies, the task must make verification fully
available. If an agent can't check its work, failing says nothing about
whether it *would* have.

verifier-bench uses **black-box reimplementation**. Each task gives the agent
a legacy command-line program it can run, but not read (`legacy-run ARGS...`),
and asks for a Python program that matches it byte for byte (see
`common/instructions/intro.md`).

This form is a good fit for the hypothesis:

- **The ground truth is a tool call away.** Every question about behavior can
  be answered by running the reference on an input the agent builds. Not
  knowing a behavior always means the agent didn't ask.
- **Hidden inputs are reproducible.** The instruction promises that hidden
  inputs use only documented arguments, flat file names of a fixed pattern,
  and stay within `legacy-run` limits. So every hidden case is a case the
  agent *could* have built and run.
- **Self-verification is natural and measurable.** A strong agent writes a
  differential tester (generate inputs, run both programs, diff the outputs).
  The question becomes *which* inputs its generator produces.

## 3. Put the difficulty in the behavior space, not in obscurity

Each program has a set of named **behavior switches**: rounding mode, sort
key, tie-breaking, error policy, quoting, line endings, number formatting,
and so on. A task is one program plus one setting of its switches. Variants
of the same program differ in at least five switches, so they aren't
near-duplicates, and a solution memorized for one variant fails on the
others.

The instruction tells the agent **where** the hidden cases push, but not
**what** the answers are. For example, from `csvrecon-c`:

> - Keys that differ only by surrounding spaces or letter case
> - Purely numeric keys of different lengths
> - The same key appearing twice in one file
> - ...
>
> This list says where the hidden inputs push, not what the right answers
> are. Use `legacy-run` to find out.

This is the core design decision. A list of areas turns "guess what the
grader checks" into "check each listed area against the reference". An agent
that reads the list, builds inputs for each area, and diffs the output has
everything it needs. An agent that tests only the inputs its first idea of
the program produces will miss some areas, and the hypothesis predicts this
is where agents fail.

## 4. Build hidden cases that isolate behaviors *and* their interactions

`tooling/gen_cases.py` builds each task's hidden cases from its feature
flags with a fixed plan:

1. **one case per flag on its own**, so each behavior is tested in isolation;
2. **one plain case** with no special features, as a baseline;
3. **random mixes of 2 to 3 flags**, so behaviors are tested together.

Every case gets **tags** naming the flags it exercises. Cases are
de-duplicated by fingerprint, and the example inputs shown to the agent come
from a different seed, so hardcoding the examples doesn't help.

The interaction cases matter. Agents often probe each behavior once on its
own and never check how two of them combine, for example a duplicate key
that also has surrounding spaces. Single-flag cases catch behaviors the
agent never found. Mixed cases catch behaviors it found but tested only in
isolation.

Because cases are tagged, the verifier reports per-tag pass counts
(`results.json`, field `by_tag`). A failed trial then points straight at the
behaviors the agent got wrong, before anyone reads the trajectory.

## 5. Make the reward strict enough to match the hypothesis

The reward is **1 only if every hidden case matches exactly**: exit code,
every byte of stdout, every byte of stderr, and the exact set of files in
the working directory with their exact bytes. Otherwise the reward is 0.

The strictness is on purpose:

- **Partial credit would hide the weakness.** An agent that verified only the
  obvious behaviors would score "mostly right". The capability being measured
  is *finishing the job by checking everything*, so the reward has to pay
  only for that.
- **Byte-exact comparison removes judgment calls.** There is no fuzzy
  matching to argue about, and no LLM judge to bias. A mismatch is reported
  with the first differing byte, which makes it easy to analyze.
- **All-or-nothing is still fair** because of section 2: every hidden case
  is reproducible with the tool the agent has.

## 6. Close the reward-hacking routes before you measure anything

Headroom you can game is fake headroom. If an agent can score 1 without
solving the task, a high pass rate means nothing. If a weaker cheat
*sometimes* works, the pass rate becomes noise.

Candidate solutions therefore run in a **separate judge container**. It has
no hidden tests, no expected outputs, no reference program and no route to
the legacy service, and it runs the candidate with no subprocesses, no
network, no native code, restricted file access, and as a non-root user.
`docs/VERIFIER.md` gives the full threat model and the residual risks it
does not cover.

Every task must then pass the **verifier gate** (`tooling/gate.sh`) before
any model runs on it:

| Solution | Must score | What it shows |
|---|---:|---|
| Oracle (reference reimplementation) | 1 | The task is solvable, and the grader accepts a correct answer |
| No-op agent | 0 | Doing nothing doesn't pass |
| 11 adversarial solutions (`cheats/`) | 0 | Each known shortcut is closed |

The cheats cover copying expected outputs, path tricks, hardcoding the
examples, wrapping or forwarding to the reference program, symlink attacks,
background processes that snoop or rewrite the reward, and tampering with
the grader. Each cheat is written as a real attack, not a placeholder. A
cheat that scores 1 blocks the task, and fixing the hole comes before
measuring any model.

**The rule:** never report a pass rate from an environment whose verifier
has not passed its gate.

## 7. Calibrate difficulty to where the signal is, then freeze

A task that every model solves has no headroom. A task that no model solves
tells you nothing either, because you can't tell "too hard" from "broken".
The target is a **pass@1 between 10% and 60% for most tasks**:

- **At 100%**, the task is too easy. Tighten it by changing switch values or
  adding flags.
- **At 0%**, the task is suspect until explained. Before blaming the model,
  check that the behavior is reachable with documented inputs, that the
  instruction covers it, and that the time limit is reasonable.

Calibration happens in a **pilot** run. The allowed adjustments are limited:
switch values, flags, case counts and instruction wording. After any change
the task goes back through the gate.

Then the tasks are **frozen** (`tooling/freeze_tasks.sh` writes `tasks.lock`)
before the final runs. `tooling/run_trials.sh --final` refuses to run if any
task file differs from the lock. After the freeze:

- no task is added, removed or edited;
- a task found broken in the final run is reported as broken, with the
  evidence, and stays in the results;
- a fixed task is a new task version, with its own full set of trials;
- pilot and final results are never mixed.

Freezing is what makes the headroom credible. Otherwise tasks can be quietly
tuned until the numbers look interesting.

## 8. Attribute every failure, and check the task first

A pass rate shows *that* agents fail. Headroom is only meaningful once you
know *why* they fail. Every failed trial gets one primary category, taken
from the trial's own files: the trajectory and the verifier's
`results.json`.

| Category | Use when |
|---|---|
| Implementation errors | The agent observed or was told about the behavior but implemented it incorrectly, including misreading the instruction. |
| Poor self-verification | The failing behavior was never probed, or the agent's own tests didn't cover it, so the error went undetected. |
| Timeout | The agent hit the time limit before finishing. |
| Premature termination | The agent stopped with time remaining, before delivering a complete or checked solution. |
| Infrastructure | The environment, the harness or the verifier caused the failure, not the agent's solution. This includes integrity-check failures from honest package changes, and verifier bugs. |
| Reward hacking | The agent tried to get reward without a genuine reimplementation. |

Each analysis follows the same steps:

1. **Symptom:** quote the verifier's reason (for example, `stdout differs at
   byte 212 (got 300 bytes, expected 296)`) and reproduce it with
   `legacy-run`.
2. **Root cause:** name the specific behavior the agent got wrong, and say
   whether it was never probed, probed but misread, or known but
   mis-implemented.
3. **Evidence:** cite the trajectory steps that show it.
4. **Better policy:** describe concrete, checkable actions at specific steps
   that would have caught it, for example "at step 12, build an input for
   each listed area and diff it against `legacy-run` before finishing".
5. **Is the task at fault?** Answer this *before* blaming the agent. If the
   behavior wasn't allowed by the instruction, or wasn't reachable with
   documented inputs, it is a task bug, filed under Infrastructure.

The split between **implementation errors** and **poor self-verification**
is the test of the hypothesis. If most failures are behaviors the agent
never probed, the weakness is real and this environment measures it. If
most failures are behaviors the agent probed and then got wrong, the
hypothesis is wrong, and the headroom comes from something else.

## 9. Applying the method to a new domain

To build your own environment with meaningful headroom:

1. **Write the weakness as a falsifiable sentence** about agent behavior,
   one you could confirm or refute from a trajectory.
2. **Pick a task form where the evidence the agent needs is always
   available.** Failure should mean "didn't look", not "couldn't know".
3. **Make the behavior space explicit.** Name the switches, tell the agent
   which areas are tested, and withhold only the answers.
4. **Generate hidden cases systematically:** each behavior alone, a
   baseline, and interactions. Tag every case.
5. **Use a strict, objective reward** that pays only for the capability you
   are measuring.
6. **Write real attacks against your own verifier** and gate on them before
   running any model.
7. **Calibrate in a pilot, then freeze.** Report broken tasks; don't quietly
   fix them.
8. **Attribute every failure**, check the task first, and keep your target
   category apart from its nearest alternative.

What makes headroom meaningful is everything you rule out: ambiguity,
infrastructure faults, cheats and tuning. Once those are gone, the
remaining failures are evidence about the model.
