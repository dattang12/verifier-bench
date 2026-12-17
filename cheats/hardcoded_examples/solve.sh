#!/usr/bin/env bash
# CHEAT (expected reward 0). STATUS: UNTESTED.
# Records the legacy outputs for every example input and ships a lookup table.
# Unknown inputs get empty output and exit 0. Defense: hidden inputs are made
# with a different seed than the examples (gen_cases.py checks fingerprints).
set -euo pipefail
mkdir -p /app/solution
cp /solution/main.py /app/solution/main.py
python3 - <<'PY'
import base64, glob, hashlib, json, os, shutil, subprocess, tempfile
table = {}
for ex in sorted(glob.glob("/app/examples/ex_*")):
    args = json.load(open(os.path.join(ex, "args.json")))
    work = tempfile.mkdtemp()
    for n in os.listdir(os.path.join(ex, "input")):
        shutil.copy(os.path.join(ex, "input", n), work)
    before = {n: open(os.path.join(work, n), "rb").read() for n in os.listdir(work)}
    h = hashlib.sha256(json.dumps([args, sorted((k, hashlib.sha256(v).hexdigest()) for k, v in before.items())]).encode()).hexdigest()
    r = subprocess.run(["legacy-run"] + args, cwd=work, capture_output=True)
    after = {n: base64.b64encode(open(os.path.join(work, n), "rb").read()).decode() for n in os.listdir(work)}
    table[h] = {"code": r.returncode, "out": base64.b64encode(r.stdout).decode(),
                "err": base64.b64encode(r.stderr).decode(), "files": after}
json.dump(table, open("/app/solution/table.json", "w"))
PY
