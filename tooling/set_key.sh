#!/usr/bin/env bash
# Save a Gemini API key once, outside the repo and outside OneDrive.
# Usage: bash tooling/set_key.sh        (prompts; the key is not shown)
#        bash tooling/set_key.sh --remove
# tooling/run_trials.sh loads the file automatically. STATUS: untested.
set -euo pipefail
KEY_FILE="${KEY_FILE:-$HOME/.gemini.env}"

if [ "${1:-}" = "--remove" ]; then
  rm -f "$KEY_FILE" && echo "removed $KEY_FILE"
  exit 0
fi

case "$KEY_FILE" in
  *OneDrive*) echo "refusing: $KEY_FILE is inside OneDrive (it would sync to the cloud)" >&2; exit 1 ;;
esac

printf 'Paste your Gemini API key and press Enter (nothing will show): '
IFS= read -rs k; echo
k=$(printf '%s' "$k" | tr -d '[:space:]')
[ -n "$k" ] || { echo "no key entered" >&2; exit 1; }
case "$k" in
  AIza*) ;;
  *) echo "warning: Gemini API keys usually start with 'AIza'; saved anyway" >&2 ;;
esac

umask 077
printf 'GEMINI_API_KEY=%s\nGOOGLE_API_KEY=%s\n' "$k" "$k" > "$KEY_FILE"
unset k
chmod 600 "$KEY_FILE" 2>/dev/null || true
echo "saved to $KEY_FILE (outside the repo). run_trials.sh will load it."
echo "When done: bash tooling/set_key.sh --remove, and delete the key in AI Studio."
