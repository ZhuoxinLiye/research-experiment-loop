#!/usr/bin/env bash
# Optional polling watcher for jobs that run outside an agent session.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
mkdir -p experiment_logs/unloaded
LOG="experiment_logs/unloaded/experiment_log_watcher.log"
PIDFILE="experiment_logs/unloaded/experiment_log_watcher.pid"
PY="${PYTHON:-python3}"
if [[ -f "$PIDFILE" ]] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  echo "already running pid=$(cat "$PIDFILE") log=$LOG"
  exit 0
fi
nohup env AGENT_NAME="watcher" "$PY" scripts/hooks/experiment_log_hook.py --watch --interval "${INTERVAL:-5}" >> "$LOG" 2>&1 &
echo $! > "$PIDFILE"
echo "started pid=$(cat "$PIDFILE") log=$LOG"
