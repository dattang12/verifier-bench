# Hidden cases (not distributed)

Generated hidden cases are not included in the public checkout (see the
repository README). To generate them, run `python3 tooling/gen_cases.py --all`
from the repository root; this requires the withheld reference programs and
task configuration. It writes `case_NNN/` folders here, each with `case.json`,
`tags.txt`, `input/` and `expected/`. Until then `test.sh` gives reward 0 with
"preflight: no hidden cases".
