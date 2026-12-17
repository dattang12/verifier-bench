#!/usr/bin/env bash
# Pin hashes of the grader's runtime from a CLEAN main image. STATUS: UNTESTED.
#
# test.sh runs in the same container the agent had root in, so the agent could
# replace python or the tools test.sh uses. This builds each task's main image
# fresh (never touched by an agent), records sha256 of those binaries, their
# shared libraries and the whole Python stdlib, and writes
# tasks/<id>/tests/pinned_hashes.txt. test.sh refuses to grade on a mismatch.
#
# Limit: a root agent that replaces /bin/bash itself runs before any check.
# No in-container verifier can close that; see README "Limitations".
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
for t in "$ROOT"/tasks/*/; do
  t=${t%/}
  id=$(basename "$t")
  tag="verifier-bench-main:$id"
  echo ">> building $tag"
  docker build -q -t "$tag" "$t/environment" > /dev/null
  docker run --rm --network none --entrypoint /bin/sh "$tag" -c '
    set -e
    py=$(readlink -f /usr/local/bin/python3)
    bins="$py /bin/bash /usr/bin/env /usr/bin/sha256sum /usr/bin/find /usr/bin/sort /usr/bin/xargs
          /usr/bin/cut /usr/bin/head /bin/grep /bin/chmod /bin/mkdir /usr/bin/printf"
    libs=$(for b in $bins; do ldd "$(readlink -f "$b")" 2>/dev/null | awk "/=>/ {print \$3} /ld-linux/ {print \$1}"; done | sort -u)
    echo "# pinned from a clean build of the main image; do not edit by hand"
    for f in $bins $libs; do
      [ -e "$f" ] || continue
      echo "$(sha256sum "$(readlink -f "$f")" | cut -d" " -f1) $(readlink -f "$f")"
    done
    echo "$(find /usr/local/lib/python3.12 \( -path "*/site-packages" -o -name __pycache__ \) -prune -o -type f -print0 \
          | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum | cut -d" " -f1) @stdlib"
  ' > "$t/tests/pinned_hashes.txt.new"
  mv "$t/tests/pinned_hashes.txt.new" "$t/tests/pinned_hashes.txt"
  echo "   wrote $id/tests/pinned_hashes.txt ($(wc -l < "$t/tests/pinned_hashes.txt") lines)"
done
