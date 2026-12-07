#!/bin/bash
# Started by Chrome (macOS) through the native messaging host manifest; not meant to be run by hand.
# Uses the project's own Python environment; errors go to launcher/logs/native_host.log.
DIR="$(cd "$(dirname "$0")" && pwd -P)"
ROOT="$(cd "$DIR/../.." && pwd -P)"
LOG="$ROOT/launcher/logs/native_host.log"
mkdir -p "$ROOT/launcher/logs"
if [ ! -x "$ROOT/.venv/bin/python" ]; then
  echo "$(date '+%Y-%m-%d %H:%M:%S') cannot start: $ROOT/.venv/bin/python is missing (see README, Run)" >> "$LOG"
  exit 1
fi
exec "$ROOT/.venv/bin/python" "$DIR/classpulse_host.py" "$@" 2>> "$LOG"
