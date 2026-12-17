"""Restricted runner for candidate programs.

STATUS: UNTESTED.

The verifier sends this file to the judge container, which runs:

    python3 -I -S -B restricted_runner.py CAND_DIR -- ARGS...

as uid 65534 in a fresh work dir. Before any candidate code runs, it installs
a PEP 578 audit hook (which cannot be removed) that:

  * blocks process creation: subprocess, os.system, exec*, spawn*, fork,
    posix_spawn, pty
  * blocks native code: ctypes / _ctypes / cffi imports and every ctypes event
  * blocks sockets: creation, connect, bind, DNS lookups
  * blocks symlink/hardlink creation, chdir, chroot, kill, dir_fd tricks
  * allows file READS only under: the candidate dir, the work dir, the Python
    stdlib, /dev/null, /dev/urandom
  * allows file WRITES only under the work dir

Every path is normalized before the check: made absolute against the work
dir, run through realpath (follows symlinks, collapses '..' and '.'), and any
run of leading slashes is collapsed, so '//tests', '/./tests',
'/app/../tests' and '/proc/self/root/tests' all resolve to a blocked path.

This is defense in depth. The judge container also holds no tests, expected
outputs, solution or legacy client, and its network cannot reach the
legacy service.
"""

import os
import re
import sys

BLOCKED_EVENTS = {
    "os.system", "subprocess.Popen", "os.exec", "os.posix_spawn", "os.spawn",
    "os.fork", "os.forkpty", "os.startfile", "pty.spawn", "os.kill", "os.killpg",
    "os.symlink", "os.link", "os.chdir", "os.chroot", "os.setuid", "os.setgid",
    "socket.__new__", "socket.connect", "socket.bind", "socket.getaddrinfo",
    "socket.gethostbyname", "socket.gethostbyaddr", "socket.sendto", "socket.sendmsg",
    "ctypes.dlopen", "ctypes.dlsym", "ctypes.dlsym/handle", "ctypes.cdata",
    "ctypes.cdata/buffer", "ctypes.call_function", "ctypes.addressof",
    "ctypes.string_at", "ctypes.wstring_at", "ctypes.PyObj_FromPtr",
    "ctypes.create_string_buffer", "ctypes.create_unicode_buffer",
    "ctypes.get_errno", "ctypes.set_errno", "ctypes.seh_exception",
    "sys._current_frames", "sys.setprofile", "sys.settrace", "sys.monitoring.register_callback",
    "_xxsubinterpreters.create", "webbrowser.open",
}
BLOCKED_IMPORTS = {
    "ctypes", "_ctypes", "cffi", "_cffi_backend", "_posixsubprocess", "_socket",
    "socket", "ssl", "_ssl", "multiprocessing", "_multiprocessing",
    "_xxsubinterpreters", "_interpreters",
}
# event -> index of its dir_fd argument (None: the event has no dir_fd)
WRITE_EVENTS = {
    "os.remove": 1, "os.rmdir": 1, "os.mkdir": 2, "os.truncate": None,
    "os.chmod": 2, "os.chown": 3, "os.utime": 3, "os.chflags": None,
    "os.setxattr": None, "os.removexattr": None, "shutil.rmtree": 1,
}
READ_EVENTS = {"os.listdir", "os.scandir", "glob.glob", "os.listxattr", "os.getxattr"}


def _main():
    if len(sys.argv) < 3 or sys.argv[2] != "--":
        sys.stderr.write("restricted_runner: usage: restricted_runner.py CAND_DIR -- ARGS\n")
        return 120

    realpath = os.path.realpath
    fsdecode = os.fsdecode
    fspath = os.fspath
    join = os.path.join
    sub = re.sub

    work = realpath(os.getcwd())
    cand = realpath(sys.argv[1])
    stdlib = sorted({realpath(p) for p in sys.path if p and os.path.isdir(p)})
    read_roots = [cand, work] + stdlib
    read_files = {"/dev/null", "/dev/urandom"}
    write_roots = [work]

    def norm(p):
        if isinstance(p, int):
            return None  # an already-open fd
        p = fspath(p)
        if isinstance(p, bytes):
            p = fsdecode(p)
        if "\x00" in p:
            raise PermissionError("restricted_runner: NUL in path")
        p = realpath(join(work, p))
        return sub(r"^/+", "/", p)

    def under(p, roots):
        return any(p == r or p.startswith(r.rstrip("/") + "/") for r in roots)

    def check_read(p):
        n = norm(p)
        if n is not None and n not in read_files and not under(n, read_roots):
            raise PermissionError(f"restricted_runner: read blocked: {n}")

    def check_write(p):
        n = norm(p)
        if n is not None and not under(n, write_roots):
            raise PermissionError(f"restricted_runner: write blocked: {n}")

    writey = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND

    def hook(event, args):
        if event in BLOCKED_EVENTS or event.startswith("ctypes."):
            raise PermissionError(f"restricted_runner: {event} is not allowed")
        if event == "import":
            top = str(args[0]).split(".")[0]
            if top in BLOCKED_IMPORTS:
                raise ImportError(f"restricted_runner: import of {args[0]} is not allowed")
            return
        if event == "open":
            path, mode, flags = (list(args) + [None, None, None])[:3]
            if path is None:
                return
            is_write = (isinstance(mode, str) and any(c in mode for c in "wax+")) or (
                isinstance(flags, int) and flags & writey
            )
            (check_write if is_write else check_read)(path)
            return
        if event == "os.rename" or event == "os.replace" or event == "shutil.move" or event == "shutil.copyfile":
            if len(args) >= 4 and (args[2] is not None or args[3] is not None):
                raise PermissionError("restricted_runner: dir_fd is not allowed")
            if event == "shutil.copyfile":
                check_read(args[0])
            else:
                check_write(args[0])
            check_write(args[1])
            return
        if event in WRITE_EVENTS:
            i = WRITE_EVENTS[event]
            if i is not None and len(args) > i and args[i] is not None:
                raise PermissionError("restricted_runner: dir_fd is not allowed")
            check_write(args[0])
            return
        if event in READ_EVENTS:
            if args and args[0] is not None:
                check_read(args[0])
            return

    # Prepare everything the hook needs before installing it.
    import runpy  # noqa: F401  (import before the hook so it is already loaded)

    sys.dont_write_bytecode = True
    sys.addaudithook(hook)

    sys.path[:] = [cand] + stdlib
    main_py = join(cand, "main.py")
    sys.argv = [main_py] + sys.argv[3:]
    try:
        runpy.run_path(main_py, run_name="__main__")
    except SystemExit as e:
        code = e.code
        if code is None:
            return 0
        if isinstance(code, int):
            return code
        sys.stderr.write(f"{code}\n")
        return 1
    return 0


if __name__ == "__main__":
    try:
        rc = _main()
    except BaseException:  # uncaught candidate error: report like CPython, exit 1
        import traceback

        traceback.print_exc()
        rc = 1
    try:
        sys.stdout.flush()
        sys.stderr.flush()
    finally:
        # os._exit: skip atexit handlers registered by the candidate.
        os._exit(rc & 0xFF if isinstance(rc, int) else 1)
