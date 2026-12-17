#!/bin/sh
# Judge entrypoint. STATUS: UNTESTED.
# Best effort: block all network traffic from the sandbox uid (65534). If the
# rule cannot be installed, the judge still starts and reports
# net_lockdown=false on /health; the verifier records that in results.json.
# The Python audit hooks in restricted_runner.py block sockets either way.
set -u
rm -f /run/judge-net-lockdown
mkdir -p /run/judge && chmod 0711 /run/judge
if iptables -A OUTPUT -m owner --uid-owner 65534 -j REJECT 2>/dev/null \
   && { ip6tables -A OUTPUT -m owner --uid-owner 65534 -j REJECT 2>/dev/null || true; }; then
  echo 1 > /run/judge-net-lockdown
fi
exec python3 -I /opt/judge/server.py
