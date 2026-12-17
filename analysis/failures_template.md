# Failure analysis: <task id>, trial <trial id>

Copy this file once per analyzed failure (`analysis/<task>-<trial>.md`).
Fill it from the trial's own files only: the agent trajectory, and the
verifier's `results.json` (per-case reasons and per-tag counts).
Step numbers refer to the trajectory's step index.

## Summary

- Task / program:
- Agent / model:
- Reward: 0      Cases passed: __ / __
- Failed tags (from `results.json` `by_tag`):
- Category (pick one): capability · exploration gap · spec misread ·
  premature stop · timeout · tooling misuse · environment/infra ·
  integrity (tampering or package changes) · verifier bug

## Symptom

What was wrong in the output. Quote the verifier reason, e.g.
`stdout differs at byte 212 (got 300 bytes, expected 296)`, and show the
expected and actual bytes around that point (reproduce with `legacy-run`).

## Root cause

The specific behavior the agent got wrong (e.g. "rounded at line level, the
reference rounds the total") and why. Was it never probed, probed but
misread, or known and mis-implemented?

## Evidence

| Step | What the agent did | What it shows |
|---|---|---|
| 12 | ran `legacy-run items.csv` on ex_1 only | never saw a half-cent input |
| 31 | wrote rounding with `round()` | banker's vs half-up not checked |
| 58 | declared done without a diff test | no self-check against legacy-run |

## What a better policy would do

Concrete, checkable actions at specific steps, e.g. "at step 12, build inputs
that isolate each listed area (half-cent amounts, ties, malformed rows) and
diff its own output against `legacy-run` byte for byte before finishing".

## Is the task at fault?

Answer before blaming the agent: was the behavior allowed by the instruction
and reachable through `legacy-run` with documented inputs? If not, file it as
a task bug (see PLAN.md freeze rule), not an agent failure.
