#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ -n "${DISPLAY:-}" ]] && command -v xset >/dev/null; then
  xset s off || true
  xset -dpms || true
  trap 'xset s on >/dev/null 2>&1 || true; xset +dpms >/dev/null 2>&1 || true' EXIT
fi
# Restart after an unexpected failure, within the graphical user's session.
while true; do
  set +e
  "$ROOT/.venv/bin/python" "$ROOT/main.py" "$@"
  STATUS=$?
  set -e
  [[ "$STATUS" == 0 ]] && break
  sleep 10
done
