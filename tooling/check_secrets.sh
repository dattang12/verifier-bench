#!/usr/bin/env bash
# Secrets check. STATUS: UNTESTED.
# Scans files that git would commit (or, outside git, every file except
# results/ and .git/) for things that look like API keys or private keys, and
# checks that per-task tokens are not tracked. Exit 1 on any finding.
# Run before every commit. It prints file:line and the pattern name, never the
# matched text.
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"

if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  mapfile -t FILES < <(git ls-files -co --exclude-standard -- . | grep -v '^results/')
  TRACKED_TOKENS=$(git ls-files -- 'tasks/*/tests/*_token' 'tasks/*/environment/judge/token' \
                   'tasks/*/environment/legacy/lock_token' | head -n 5)
else
  mapfile -t FILES < <(find . -type f ! -path './.git/*' ! -path './results/*' | sed 's#^\./##')
  TRACKED_TOKENS=""
fi

PATTERNS=(
  'anthropic_key:sk-ant-[A-Za-z0-9_-]{20,}'
  'openai_key:sk-(proj-)?[A-Za-z0-9]{32,}'
  'aws_access_key:AKIA[0-9A-Z]{16}'
  'github_token:gh[pousr]_[A-Za-z0-9]{36,}'
  'slack_token:xox[abprs]-[A-Za-z0-9-]{10,}'
  'google_key:AIza[0-9A-Za-z_-]{35}'
  'private_key:-----BEGIN [A-Z ]*PRIVATE KEY-----'
  'generic_assignment:(api[_-]?key|secret|password|auth[_-]?token)["'"'"']?[[:space:]]*[:=][[:space:]]*["'"'"'][A-Za-z0-9/+_-]{16,}["'"'"']'
)

found=0
for f in "${FILES[@]}"; do
  [ -f "$f" ] || continue
  case "$f" in tooling/check_secrets.sh) continue ;; esac
  for p in "${PATTERNS[@]}"; do
    name=${p%%:*}; re=${p#*:}
    lines=$(grep -nIEi -- "$re" "$f" 2>/dev/null | cut -d: -f1 | tr '\n' ',' | sed 's/,$//')
    if [ -n "$lines" ]; then echo "SECRET? $f:$lines ($name)"; found=1; fi
  done
done
for env_file in .env .env.local; do
  if printf '%s\n' "${FILES[@]}" | grep -qx "$env_file"; then echo "SECRET? $env_file would be committed"; found=1; fi
done
if [ -n "$TRACKED_TOKENS" ]; then
  echo "TOKENS TRACKED (should be gitignored):"; echo "$TRACKED_TOKENS"; found=1
fi
if [ "$found" = 0 ]; then echo "check_secrets: clean (${#FILES[@]} files scanned)"; fi
exit "$found"
