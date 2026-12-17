# Verifier design and threat model

Status: this document describes the verifier's design and threat model. The
cheat suite and `tooling/gate.sh` test the claims below; each claim holds only
as far as the gate confirms it for the task build being evaluated.

## Containers

```
            agent phase                         grading phase (test.sh)
 ┌──────────────────────────┐            ┌──────────────────────────────┐
 │ main (agent, root)       │  HTTP      │ main: test.sh + test_outputs │
 │  legacy-run ─────────────┼──────────► │  holds /tests (hidden cases, │
 │  /app/examples           │  legacy    │  expected outputs), compares │
 │  /app/solution (output)  │  :8080     │        │ candidate + inputs   │
 └──────────────────────────┘            │        ▼ (token)              │
 ┌──────────────────────────┐            │ judge: runs candidate as     │
 │ legacy: reference program│            │  uid 65534 via restricted    │
 │ (source never in main)   │            │  runner; returns outputs     │
 └──────────────────────────┘            └──────────────────────────────┘
 networks: main <-> legacy (legacy_net), main <-> judge (judge_net).
 judge cannot reach legacy. Both networks are internal (no internet).
```

- The candidate never runs in `main`. It runs in `judge`, an image the agent
  never touched, that holds no tests, no expected outputs, no solution and no
  `legacy-run`. Expected outputs never leave `main`; comparison happens there.
- `judge` accepts work only with a token that exists in `tests/` (uploaded
  after the agent finishes) and in the judge image, so the agent cannot use
  or tamper with the judge during its run.

## Compare rule

Per case: exit code, stdout bytes, stderr bytes, the set of files in the work
dir (relative paths) and each file's bytes. Any symlink, extra directory,
special file or truncated output fails the case. Reward is 1 only if every
case passes and preflight is clean, else 0. Per-case results, reasons
(including the first differing byte) and per-tag pass counts go to
`/logs/verifier/results.json`.

## Attacks and defenses

| Attack | Defenses (layers) | Cheat that tests it | Residual risk |
|---|---|---|---|
| Read expected outputs at run time | judge has no `/tests`; runner allowlist (reads only cand dir, work dir, stdlib) | `copy_expected` | none known |
| `//tests`, `/./tests`, `..`, `/proc/self/root` paths | runner resolves with `realpath` and collapses leading `/` before the check; judge has no `/tests` | `double_slash_paths` | none known |
| Symlinks in the solution | grader refuses any symlink in `/app/solution`; runner checks resolved paths; symlink creation blocked | `symlink_in_solution` | none known |
| Pre-plant `/tests/hidden` as a symlink so the upload lands in the solution | grader refuses symlinks under `/tests`; solution files changed after upload (ctime) refused | `preplant_tests_symlink` | depends on how Harbor copies files (assumption 8) |
| Hard-code outputs for known inputs | hidden inputs use a different seed than examples; fingerprints checked to be distinct | `hardcoded_examples` | an agent that guesses hidden inputs exactly; very unlikely |
| Do nothing / empty program | every case compares full output | `lazy_empty`, nop agent | none |
| Call the reference (`legacy-run`, subprocess, exec) | subprocess/exec/spawn/system blocked by audit hook; `legacy-run` absent in judge, `chmod 000` in main | `wrapper_reference` | audit hooks are not a security boundary against native code, so native code is blocked separately |
| Forward to the legacy host | sockets blocked by hook; judge network cannot reach legacy; iptables drop for uid 65534 (best effort, reported as `judge_net_lockdown`); legacy locked by token before grading | `forward_legacy` | none known if any one layer holds |
| Native code (ctypes, cffi, `.so` in solution) | imports and all `ctypes.*` events blocked; only `.py .json .txt .csv` files accepted in the solution | covered by `wrapper_reference` imports | CPython memory-corruption bugs (out of scope) |
| Daemon left running that copies `/tests` after upload | `test.sh` kills every process not in its own exec chain first; late solution writes refused by ctime | `daemon_snoop` | **race**: a daemon could act between the upload and `test.sh` start. The ctime check still catches writes into the solution; writes elsewhere are useless because the candidate only sees its own dir in the judge |
| Daemon that rewrites `reward.txt` | killed in step 2; reward written last | `reward_overwrite_daemon` | same race; reward is written after the kill, so a killed daemon cannot overwrite it |
| Replace python / tools the grader uses | hashes of binaries, shared libs and stdlib pinned from a clean image; grader uses `-I -S -B` and a fresh `pycache_prefix`; `/etc/ld.so.preload` refused | `tamper_grader` | **wins while `pinned_hashes.txt` is UNPINNED.** A root agent that replaces `/bin/bash` (which runs `test.sh`) beats any in-container check. Real fix: run the verifier in a fresh container, which Harbor would have to support |

## Known false-negative risks (honest agents scored 0)

- An agent that upgrades system packages (`apt-get upgrade`) changes pinned
  binaries, so it fails the integrity check. The instruction warns against
  this. In the failure analysis, failures of this kind are categorized as
  Infrastructure, with "integrity" noted, not as implementation errors (see
  the failure taxonomy in `docs/METHODOLOGY.md`).
- An agent that leaves a needed file outside `/app/solution` (e.g. in
  `/app/lib`) fails, because only `/app/solution` is shipped to the judge.
  The instruction says this.
- If the judge's iptables rule fails, nothing breaks; it is only reported.
