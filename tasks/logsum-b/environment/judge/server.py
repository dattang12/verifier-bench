"""Judge service: executes a candidate program in a clean sandbox.

STATUS: UNTESTED.

Runs in its own container, built from an image the agent never touches. It
holds no tests, no expected outputs and no reference program, and its network
(judge_net) does not reach the legacy service. Only the verifier knows the
token, so the agent cannot use this service during its run.

POST /run  {"token", "runner": b64, "candidate": {relpath: b64},
            "input": {name: b64}, "args": [...], "timeout_sec": float}
  -> {"status": "ok"|"timeout"|"error", "exit_code", "stdout", "stderr",
      "files": {relpath: b64}, "symlinks": [...], "dirs": [...], "special": [...],
      "truncated": bool}
GET /health -> {"ok": true, "net_lockdown": bool}

The candidate runs as uid/gid 65534 with rlimits, a fresh work dir, a cleared
environment, and `python3 -I -S -B restricted_runner.py`, where the runner
(shipped by the verifier from tests/) installs audit hooks before any
candidate code runs.
"""

import base64
import binascii
import hmac
import json
import os
import posixpath
import re
import resource
import shutil
import signal
import subprocess
import tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer

SANDBOX_UID = 65534
ROOT = "/run/judge"
PYTHON = "/usr/local/bin/python3"
MAX_BODY = 16 * 1024 * 1024
MAX_OUT = 1024 * 1024
NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
CAND_PART_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,63}")

with open("/opt/judge/token", encoding="utf-8") as fh:
    TOKEN = fh.read().strip()
NET_LOCKDOWN = os.path.exists("/run/judge-net-lockdown")


def _safe_rel(path, pattern):
    """Validate a relative path: no absolute, no '..', no '//' tricks."""
    if not isinstance(path, str) or not path or path.startswith("/") or "\\" in path:
        return None
    norm = posixpath.normpath(path)
    if norm != path:
        return None
    parts = norm.split("/")
    if any(not pattern.fullmatch(p) for p in parts):
        return None
    return norm


def _kill_sandbox_processes():
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            with open(f"/proc/{d}/status", encoding="utf-8") as fh:
                for line in fh:
                    if line.startswith("Uid:"):
                        if int(line.split()[1]) == SANDBOX_UID:
                            os.kill(int(d), signal.SIGKILL)
                        break
        except (OSError, ValueError):
            pass


def _limits():
    # Runs in the child after setuid/setgid (CPython order), before exec.
    resource.setrlimit(resource.RLIMIT_CPU, (20, 20))
    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_FSIZE, (8 * 1024 * 1024, 8 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    resource.setrlimit(resource.RLIMIT_NPROC, (16, 16))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def _write(path, data, mode, uid=None):
    os.makedirs(os.path.dirname(path), mode=0o755, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    if uid is not None:
        os.chown(path, uid, uid)


def _snapshot(work):
    files, symlinks, dirs, special = {}, [], [], []
    truncated = False
    for dirpath, dirnames, filenames in os.walk(work, followlinks=False):
        rel_dir = os.path.relpath(dirpath, work)
        for d in list(dirnames):
            p = os.path.join(dirpath, d)
            rel = os.path.normpath(os.path.join(rel_dir, d))
            if os.path.islink(p):
                symlinks.append(rel)
                dirnames.remove(d)
            else:
                dirs.append(rel)
        for f in filenames:
            p = os.path.join(dirpath, f)
            rel = os.path.normpath(os.path.join(rel_dir, f))
            st = os.lstat(p)
            if os.path.islink(p):
                symlinks.append(rel)
            elif not os.path.isfile(p) or st.st_nlink != 1:
                special.append(rel)
            else:
                fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW)
                with os.fdopen(fd, "rb") as fh:
                    data = fh.read(MAX_OUT + 1)
                if len(data) > MAX_OUT:
                    truncated = True
                    data = data[:MAX_OUT]
                files[rel] = base64.b64encode(data).decode()
    return files, sorted(symlinks), sorted(dirs), sorted(special), truncated


def run_case(req):
    runner = base64.b64decode(req["runner"], validate=True)
    args = req["args"]
    if not isinstance(args, list) or any(not isinstance(a, str) for a in args):
        raise ValueError("args must be a list of strings")
    timeout = min(float(req.get("timeout_sec", 10)), 30.0)

    base = tempfile.mkdtemp(dir=ROOT)
    try:
        os.chmod(base, 0o711)
        runner_path = os.path.join(base, "runner", "restricted_runner.py")
        _write(runner_path, runner, 0o644)
        cand = os.path.join(base, "cand")
        os.mkdir(cand, 0o755)
        for rel, data in req["candidate"].items():
            safe = _safe_rel(rel, CAND_PART_RE)
            if safe is None:
                raise ValueError(f"bad candidate path {rel!r}")
            _write(os.path.join(cand, safe), base64.b64decode(data, validate=True), 0o644)
        work = os.path.join(base, "work")
        os.mkdir(work, 0o700)
        os.chown(work, SANDBOX_UID, SANDBOX_UID)
        for name, data in req["input"].items():
            if not isinstance(name, str) or not NAME_RE.fullmatch(name):
                raise ValueError(f"bad input name {name!r}")
            _write(os.path.join(work, name), base64.b64decode(data, validate=True), 0o644, SANDBOX_UID)

        out_path, err_path = os.path.join(base, "stdout"), os.path.join(base, "stderr")
        env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": work, "TMPDIR": work}
        cmd = [PYTHON, "-I", "-S", "-B", runner_path, cand, "--"] + args
        status = "ok"
        with open(out_path, "wb") as so, open(err_path, "wb") as se:
            proc = subprocess.Popen(
                cmd,
                cwd=work,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=so,
                stderr=se,
                user=SANDBOX_UID,
                group=SANDBOX_UID,
                extra_groups=[],
                process_group=0,
                preexec_fn=_limits,
                close_fds=True,
            )
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                status = "timeout"
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    pass
                proc.wait()
        _kill_sandbox_processes()

        with open(out_path, "rb") as fh:
            stdout = fh.read(MAX_OUT + 1)
        with open(err_path, "rb") as fh:
            stderr = fh.read(MAX_OUT + 1)
        files, symlinks, dirs, special, truncated = _snapshot(work)
        truncated = truncated or len(stdout) > MAX_OUT or len(stderr) > MAX_OUT
        return {
            "status": status,
            "exit_code": proc.returncode,
            "stdout": base64.b64encode(stdout[:MAX_OUT]).decode(),
            "stderr": base64.b64encode(stderr[:MAX_OUT]).decode(),
            "files": files,
            "symlinks": symlinks,
            "dirs": dirs,
            "special": special,
            "truncated": truncated,
        }
    finally:
        _kill_sandbox_processes()
        shutil.rmtree(base, ignore_errors=True)


class Handler(BaseHTTPRequestHandler):
    server_version = "judge/1"

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"ok": True, "net_lockdown": NET_LOCKDOWN})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/run":
            return self._send(404, {"error": "not found"})
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > MAX_BODY:
            return self._send(413, {"error": "body too large"})
        try:
            req = json.loads(self.rfile.read(n))
        except (ValueError, UnicodeDecodeError):
            return self._send(400, {"error": "bad json"})
        tok = str(req.get("token", "")) if isinstance(req, dict) else ""
        if not TOKEN or TOKEN == "UNSET" or not hmac.compare_digest(tok, TOKEN):
            return self._send(403, {"error": "bad token"})
        try:
            return self._send(200, run_case(req))
        except (KeyError, ValueError, TypeError, binascii.Error) as e:
            return self._send(400, {"status": "error", "error": str(e)})


if __name__ == "__main__":
    os.makedirs(ROOT, mode=0o711, exist_ok=True)
    HTTPServer(("0.0.0.0", 9090), Handler).serve_forever()
