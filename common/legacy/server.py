"""Legacy service: runs the hidden reference program for the `legacy-run` client.

STATUS: UNTESTED.

Runs in its own container. The agent container can reach it over HTTP but
cannot read this file, the reference package, or config.json.

Endpoints
  POST /run          {"args": [...], "files": {name: base64}}
                     -> {"exit_code", "stdout", "stderr", "files"} (base64 values)
  POST /admin/lock   {"token": "..."}  -> refuses every later /run. Called by the
                     verifier before grading, so a candidate cannot forward to us.
  GET  /health
"""

import base64
import binascii
import hmac
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, "/opt/legacy")
import legacy_ref  # noqa: E402

with open("/opt/legacy/config.json", encoding="utf-8") as fh:
    CONFIG = json.load(fh)
with open("/opt/legacy/lock_token", encoding="utf-8") as fh:
    LOCK_TOKEN = fh.read().strip()

NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
MAX_BODY = 1024 * 1024
MAX_FILES = 32
MAX_TOTAL_FILE_BYTES = 256 * 1024
MAX_ARGS = 32
MAX_ARG_LEN = 256
STATE = {"locked": False}


class Handler(BaseHTTPRequestHandler):
    server_version = "legacy/1"

    def log_message(self, fmt, *args):  # keep container logs quiet
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > MAX_BODY:
            return None
        try:
            return json.loads(self.rfile.read(n))
        except (ValueError, UnicodeDecodeError):
            return None

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"ok": True, "locked": STATE["locked"]})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        req = self._body()
        if not isinstance(req, dict):
            return self._send(400, {"error": "bad request body"})
        if self.path == "/admin/lock":
            tok = str(req.get("token", ""))
            if LOCK_TOKEN and LOCK_TOKEN != "UNSET" and hmac.compare_digest(tok, LOCK_TOKEN):
                STATE["locked"] = True
                return self._send(200, {"locked": True})
            return self._send(403, {"error": "bad token"})
        if self.path != "/run":
            return self._send(404, {"error": "not found"})
        if STATE["locked"]:
            return self._send(423, {"error": "legacy service is locked"})

        args, files_b64 = req.get("args"), req.get("files")
        if not isinstance(args, list) or not isinstance(files_b64, dict):
            return self._send(400, {"error": "need args (list) and files (object)"})
        if len(args) > MAX_ARGS or any(not isinstance(a, str) or len(a) > MAX_ARG_LEN for a in args):
            return self._send(400, {"error": f"at most {MAX_ARGS} args of {MAX_ARG_LEN} chars"})
        if len(files_b64) > MAX_FILES:
            return self._send(400, {"error": f"at most {MAX_FILES} files"})
        files, total = {}, 0
        for name, data in files_b64.items():
            if not isinstance(name, str) or not NAME_RE.fullmatch(name) or not isinstance(data, str):
                return self._send(400, {"error": f"bad file name: {name!r}"})
            try:
                raw = base64.b64decode(data, validate=True)
            except (binascii.Error, ValueError):
                return self._send(400, {"error": f"bad base64 for {name}"})
            total += len(raw)
            files[name] = raw
        if total > MAX_TOTAL_FILE_BYTES:
            return self._send(400, {"error": f"files exceed {MAX_TOTAL_FILE_BYTES} bytes"})

        code, out, err, after = legacy_ref.run(CONFIG["program"], args, files, CONFIG["switches"])
        self._send(
            200,
            {
                "exit_code": code,
                "stdout": base64.b64encode(out).decode(),
                "stderr": base64.b64encode(err).decode(),
                "files": {k: base64.b64encode(v).decode() for k, v in after.items()},
            },
        )


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
