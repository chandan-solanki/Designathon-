#!/usr/bin/env bash
# Runs the FastAPI backend and Next.js frontend together for local dev.
# Usage: ./dev.sh   (from Git Bash, at the repo root)
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_DIR="$SCRIPT_DIR/.dev-logs"
mkdir -p "$LOG_DIR"

# Overridable so a port clash can be worked around without editing this file:
#   BACKEND_PORT=8001 ./dev.sh
# If you change it, change BACKEND_API_URL in frontend/.env.local to match --
# the Next.js proxy reads that, not this, and a mismatch surfaces only as
# ECONNREFUSED on every /api/* call.
BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-3000}"

# npm/uv spawn child processes (node, python) that don't reliably die with
# the wrapper's own PID on Windows, so shutdown also frees ports directly
# rather than trusting `kill` on the tracked PID alone.
kill_port() {
  local port="$1"
  local pid
  for pid in $(netstat -ano | grep "LISTENING" | grep -E ":${port}[[:space:]]" | awk '{print $NF}' | sort -u); do
    # //T (tree-kill): uvicorn --reload spawns the real server as a
    # multiprocessing child of the reloader watcher process, and the two
    # don't always share the PID netstat reports as the socket's owner —
    # killing only that one PID can leave the other half running.
    taskkill //F //T //PID "$pid" >/dev/null 2>&1 || true
  done
}

cleanup() {
  echo ""
  echo "Stopping servers..."
  [ -n "${TAIL_PID:-}" ] && kill "$TAIL_PID" 2>/dev/null
  [ -n "${BACKEND_PID:-}" ] && kill "$BACKEND_PID" 2>/dev/null
  [ -n "${FRONTEND_PID:-}" ] && kill "$FRONTEND_PID" 2>/dev/null
  sleep 1
  kill_port "$BACKEND_PORT"
  kill_port "$FRONTEND_PORT"
  exit 0
}
trap cleanup INT TERM EXIT

echo "Freeing ports $BACKEND_PORT/$FRONTEND_PORT if anything's still bound to them..."
kill_port "$BACKEND_PORT"
kill_port "$FRONTEND_PORT"

echo "Starting backend on :$BACKEND_PORT..."
(cd "$SCRIPT_DIR/backend" && uv run uvicorn app.main:app --reload --port "$BACKEND_PORT") \
  > "$LOG_DIR/backend.log" 2>&1 &
BACKEND_PID=$!

echo "Starting frontend on :$FRONTEND_PORT..."
(cd "$SCRIPT_DIR/frontend" && npm run dev) \
  > "$LOG_DIR/frontend.log" 2>&1 &
FRONTEND_PID=$!

echo ""
echo "Backend:  http://localhost:$BACKEND_PORT  (log: $LOG_DIR/backend.log)"
echo "Frontend: http://localhost:$FRONTEND_PORT (log: $LOG_DIR/frontend.log)"
echo "Press Ctrl+C to stop both."
echo ""

# Stream both logs to this terminal, prefixed so it's clear which is which.
tail -n +1 -f "$LOG_DIR/backend.log" "$LOG_DIR/frontend.log" &
TAIL_PID=$!

wait "$BACKEND_PID" "$FRONTEND_PID"
