#!/usr/bin/env bash
# Force-frees the dev ports dev.sh uses, in case Ctrl+C didn't clean up
# (e.g. the terminal was closed instead, or a process got orphaned).
# Usage: ./stop.sh
set -uo pipefail

BACKEND_PORT=8000
FRONTEND_PORT=3000

kill_port() {
  local port="$1"
  local pid
  local found=0
  for pid in $(netstat -ano | grep "LISTENING" | grep -E ":${port}[[:space:]]" | awk '{print $NF}' | sort -u); do
    echo "Stopping process $pid on port $port"
    taskkill //F //T //PID "$pid" >/dev/null 2>&1 && found=1
  done
  if [ "$found" -eq 0 ]; then
    echo "Nothing listening on port $port"
  fi
  return 0
}

kill_port "$BACKEND_PORT"
kill_port "$FRONTEND_PORT"
exit 0
