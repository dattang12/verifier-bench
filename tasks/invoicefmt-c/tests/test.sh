#!/usr/bin/env bash
# Harbor verifier entry point.
#
# Harbor contract (docs/HARBOR_ASSUMPTIONS.md item 6): after the agent
# finishes, Harbor copies tests/ to /tests in the main container, runs
# `bash /tests/test.sh`, and reads the reward from /logs/verifier/reward.txt.
#
# Order matters: fail closed first, then remove anything the agent phase left
# running, then check integrity, then grade with a clean interpreter.
set -u
OUT=/logs/verifier
mkdir -p "$OUT"
echo 0 > "$OUT/reward.txt"   # anything that goes wrong below leaves reward 0

# 1. Only root may read the tests (the candidate never runs here anyway).
chmod 0700 /tests 2>/dev/null || true

# 2. Kill every process left from the agent phase (e.g. a daemon waiting for
#    /tests to appear). Keep PID 1, this shell, its ancestors (the exec chain
#    Harbor used), and direct children of those ancestors (e.g. a `tee` that
#    captures our output). Daemons are re-parented to PID 1, so they are not
#    kept. Builtins only, so the loop creates no new processes.
ppid_of() {
  local k v
  PP=""
  while read -r k v; do
    if [ "$k" = "PPid:" ]; then PP=$v; return; fi
  done 2>/dev/null < "/proc/$1/status"
}
# Also keep the container's own keep-alive chain (Harbor runs
# `sh -c "sleep infinity"` under docker-init, so it is not PID 1): processes
# that started within ~1s of PID 1, before any agent code could run. Start
# time comes from the kernel (/proc/PID/stat field 22), so an agent cannot fake it.
start_of() {
  local s
  ST=""
  s=$(< "/proc/$1/stat") 2>/dev/null || return
  s=${s##*) }
  set -- $s
  ST=${20:-}
}
start_of 1; boot=${ST:-0}
anc=" $$ "
p=$$
while :; do
  ppid_of "$p"; p=$PP
  case "$p" in ''|0|1) break ;; esac
  anc="$anc$p "
done
killed=0
for d in /proc/[0-9]*; do
  pid=${d#/proc/}
  [ "$pid" = 1 ] && continue
  case "$anc" in *" $pid "*) continue ;; esac
  ppid_of "$pid"
  case "$anc" in *" $PP "*) continue ;; esac
  start_of "$pid"
  if [ -n "$ST" ] && [ "$ST" -le $((boot + 100)) ]; then continue; fi
  kill -9 "$pid" 2>/dev/null && killed=$((killed + 1))
done

# 3. Integrity checks against hashes pinned from the clean image
#    (tooling/pin_image_hashes.sh). Unpinned -> recorded, not fatal, so the
#    gate can still run; the tamper cheat is expected to succeed until pinned.
integrity="unpinned"
if [ -e /etc/ld.so.preload ]; then
  echo '{"error": "/etc/ld.so.preload exists"}' > "$OUT/results.json"
  exit 0
fi
if ! head -n1 /tests/pinned_hashes.txt 2>/dev/null | grep -q '^UNPINNED'; then
  integrity="ok"
  while read -r want path; do
    case "$want" in ''|'#'*) continue ;; esac
    if [ "$path" = "@stdlib" ]; then
      got=$(find /usr/local/lib/python3.12 \( -path '*/site-packages' -o -name __pycache__ \) -prune -o -type f -print0 \
            | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum | cut -d' ' -f1)
    else
      got=$(sha256sum "$path" 2>/dev/null | cut -d' ' -f1)
    fi
    if [ "$got" != "$want" ]; then integrity="mismatch:$path"; break; fi
  done < /tests/pinned_hashes.txt
  if [ "$integrity" != "ok" ]; then
    printf '{"error": "integrity check failed", "detail": "%s"}\n' "$integrity" > "$OUT/results.json"
    exit 0
  fi
fi

# 4. The client is not needed for grading; make it unusable.
chmod 000 /usr/local/bin/legacy-run 2>/dev/null || true

# 5. Grade with an isolated interpreter and an empty environment.
#    pycache_prefix points at a fresh empty dir, so no __pycache__ the agent
#    could have planted in the stdlib is ever loaded.
PYC=$(mktemp -d)
exec env -i PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 \
  PREFLIGHT_INTEGRITY="$integrity" PREFLIGHT_KILLED="$killed" \
  /usr/local/bin/python3 -I -S -B -X pycache_prefix="$PYC" /tests/test_outputs.py
