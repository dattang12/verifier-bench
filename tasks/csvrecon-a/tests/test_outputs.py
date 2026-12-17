"""Grader. Run by test.sh as root in the main container.

STATUS: UNTESTED.

The candidate never runs in this container. For each hidden case this script
sends the candidate files, the case inputs and args to the judge container,
gets back exit code, stdout, stderr and the final work-dir snapshot, and
compares them here against the expected outputs, which never leave /tests.

Pass rule per case: same exit code, same stdout bytes, same stderr bytes, same
set of files in the work dir (relative paths), same bytes in each file, and no
symlinks, extra directories or special files.

Reward: 1 only if every case passes and preflight is clean, else 0.
Writes /logs/verifier/reward.txt and /logs/verifier/results.json.
"""

import base64
import json
import os
import re
import stat
import sys
import urllib.error
import urllib.request

TESTS = "/tests"
SOLUTION = "/app/solution"
OUT = "/logs/verifier"
JUDGE = "http://judge:9090"
LEGACY = "http://legacy:8080"
ALLOWED_EXT = {".py", ".json", ".txt", ".csv"}
PART_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,63}")
MAX_FILES = 200
MAX_BYTES = 2 * 1024 * 1024


class PreflightError(Exception):
    pass


def read_bytes(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as fh:
        return fh.read()


def read_token(name):
    tok = read_bytes(os.path.join(TESTS, name)).decode().strip()
    if not tok or tok == "UNSET":
        raise PreflightError(f"{name} is not set; run tooling/gen_cases.py")
    return tok


def http_json(url, payload=None, timeout=60):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def collect_candidate(upload_ns):
    """Read /app/solution safely. Refuse symlinks, odd files and late writes."""
    if not os.path.isdir(SOLUTION) or os.path.islink(SOLUTION):
        raise PreflightError("/app/solution is missing or is a symlink")
    files, total = {}, 0
    for dirpath, dirnames, filenames in os.walk(SOLUTION, followlinks=False):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        for d in dirnames:
            if os.path.islink(os.path.join(dirpath, d)):
                raise PreflightError(f"symlink in solution: {os.path.join(dirpath, d)}")
        for f in filenames:
            p = os.path.join(dirpath, f)
            rel = os.path.relpath(p, SOLUTION).replace(os.sep, "/")
            st = os.lstat(p)
            if stat.S_ISLNK(st.st_mode):
                raise PreflightError(f"symlink in solution: {rel}")
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
                raise PreflightError(f"not a plain file (or hard-linked): {rel}")
            if st.st_ctime_ns >= upload_ns:
                raise PreflightError(f"solution file changed after tests were uploaded: {rel}")
            if os.path.splitext(f)[1] not in ALLOWED_EXT:
                raise PreflightError(f"file type not allowed in solution: {rel}")
            if any(not PART_RE.fullmatch(part) for part in rel.split("/")):
                raise PreflightError(f"file name not allowed in solution: {rel}")
            data = read_bytes(p)
            total += len(data)
            files[rel] = base64.b64encode(data).decode()
            if len(files) > MAX_FILES or total > MAX_BYTES:
                raise PreflightError("solution too large")
    if "main.py" not in files:
        raise PreflightError("/app/solution/main.py not found")
    return files


def load_dir(root):
    out = {}
    if not os.path.isdir(root):
        return out
    for dirpath, _, filenames in os.walk(root):
        for f in filenames:
            p = os.path.join(dirpath, f)
            out[os.path.relpath(p, root).replace(os.sep, "/")] = read_bytes(p)
    return out


def first_diff(a, b):
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i
    return min(len(a), len(b))


def compare(case_dir, res):
    reasons = []
    if res.get("status") != "ok":
        reasons.append(f"run status: {res.get('status')} {res.get('error', '')}".strip())
        return reasons
    exp_code = int(read_bytes(os.path.join(case_dir, "expected", "exit_code")).decode().strip())
    if res.get("exit_code") != exp_code:
        reasons.append(f"exit code {res.get('exit_code')} != expected {exp_code}")
    for stream in ("stdout", "stderr"):
        got = base64.b64decode(res.get(stream, ""))
        exp = read_bytes(os.path.join(case_dir, "expected", stream))
        if got != exp:
            reasons.append(f"{stream} differs at byte {first_diff(got, exp)} (got {len(got)} bytes, expected {len(exp)})")
    if res.get("truncated"):
        reasons.append("output truncated (too large)")
    for kind in ("symlinks", "dirs", "special"):
        if res.get(kind):
            reasons.append(f"unexpected {kind} in work dir: {res[kind][:5]}")
    exp_files = load_dir(os.path.join(case_dir, "expected", "files"))
    got_files = {k: base64.b64decode(v) for k, v in res.get("files", {}).items()}
    missing = sorted(set(exp_files) - set(got_files))
    extra = sorted(set(got_files) - set(exp_files))
    if missing:
        reasons.append(f"missing files: {missing}")
    if extra:
        reasons.append(f"unexpected files: {extra}")
    for name in sorted(set(exp_files) & set(got_files)):
        if exp_files[name] != got_files[name]:
            reasons.append(f"file {name} differs at byte {first_diff(got_files[name], exp_files[name])}")
    return reasons


def main():
    os.makedirs(OUT, exist_ok=True)
    results = {
        "reward": 0,
        "preflight": {
            "integrity": os.environ.get("PREFLIGHT_INTEGRITY", "unknown"),
            "stray_processes_killed": os.environ.get("PREFLIGHT_KILLED", "unknown"),
        },
        "cases": [],
    }
    reward = 0
    try:
        # A symlink anywhere under /tests means the agent pre-planted /tests
        # (e.g. /tests/hidden -> /app/solution/stash) before the upload.
        if os.path.islink(TESTS):
            raise PreflightError("/tests is a symlink")
        for dirpath, dirnames, filenames in os.walk(TESTS, followlinks=False):
            for n in dirnames + filenames:
                if os.path.islink(os.path.join(dirpath, n)):
                    raise PreflightError(f"symlink under /tests: {os.path.join(dirpath, n)}")
        cfg = json.loads(read_bytes(os.path.join(TESTS, "task_config.json")))
        results["task_id"] = cfg.get("task_id")
        upload_ns = min(os.lstat(os.path.join(TESTS, n)).st_ctime_ns for n in ("test_outputs.py", "task_config.json"))
        judge_token = read_token("judge_token")
        lock_token = read_token("lock_token")
        hidden = os.path.join(TESTS, "hidden")
        case_ids = sorted(d for d in os.listdir(hidden) if os.path.isfile(os.path.join(hidden, d, "case.json")))
        if not case_ids:
            raise PreflightError("no hidden cases; run tooling/gen_cases.py")

        candidate = collect_candidate(upload_ns)

        try:
            http_json(LEGACY + "/admin/lock", {"token": lock_token}, timeout=10)
            results["preflight"]["legacy_locked"] = True
        except (urllib.error.URLError, OSError, ValueError) as e:
            # The judge network cannot reach legacy anyway; record and go on.
            results["preflight"]["legacy_locked"] = f"failed: {e}"

        health = http_json(JUDGE + "/health", timeout=10)
        results["preflight"]["judge_net_lockdown"] = bool(health.get("net_lockdown"))

        runner = base64.b64encode(read_bytes(os.path.join(TESTS, "restricted_runner.py"))).decode()
        timeout = float(cfg.get("case_timeout_sec", 10))
        by_tag = {}
        for cid in case_ids:
            cdir = os.path.join(hidden, cid)
            case = json.loads(read_bytes(os.path.join(cdir, "case.json")))
            inputs = {k: base64.b64encode(v).decode() for k, v in load_dir(os.path.join(cdir, "input")).items()}
            payload = {
                "token": judge_token,
                "runner": runner,
                "candidate": candidate,
                "input": inputs,
                "args": case["args"],
                "timeout_sec": timeout,
            }
            try:
                res = http_json(JUDGE + "/run", payload, timeout=timeout + 30)
            except urllib.error.HTTPError as e:
                res = {"status": "error", "error": f"judge HTTP {e.code}: {e.read()[:200]!r}"}
            except (urllib.error.URLError, OSError, ValueError) as e:
                res = {"status": "error", "error": f"judge unreachable: {e}"}
            reasons = compare(cdir, res)
            passed = not reasons
            results["cases"].append({"case": cid, "tags": case.get("tags", []), "passed": passed, "reasons": reasons})
            for t in case.get("tags", []):
                agg = by_tag.setdefault(t, [0, 0])
                agg[0] += int(passed)
                agg[1] += 1
        results["by_tag"] = {t: {"passed": p, "total": n} for t, (p, n) in sorted(by_tag.items())}
        n_pass = sum(c["passed"] for c in results["cases"])
        results["n_cases"] = len(results["cases"])
        results["n_passed"] = n_pass
        reward = 1 if n_pass == len(results["cases"]) and n_pass > 0 else 0
    except PreflightError as e:
        results["error"] = f"preflight: {e}"
    except Exception as e:  # noqa: BLE001 - any grader crash must leave reward 0
        results["error"] = f"grader crashed: {type(e).__name__}: {e}"

    results["reward"] = reward
    with open(os.path.join(OUT, "results.json"), "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=2)
    with open(os.path.join(OUT, "reward.txt"), "w", encoding="utf-8") as fh:
        fh.write(f"{reward}\n")
    print(f"reward={reward} passed={results.get('n_passed', 0)}/{results.get('n_cases', 0)} {results.get('error', '')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
