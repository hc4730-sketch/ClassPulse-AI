#!/bin/bash
# ClassPulse launcher: start / open / stop the ClassPulse Streamlit app for this project only.
#
#   launcher/classpulse_launcher.sh open     start ClassPulse if needed, then open it in the browser
#   launcher/classpulse_launcher.sh stop     stop the service this launcher started (nothing else)
#   launcher/classpulse_launcher.sh status   print what is running
#
# Used by launcher/ClassPulse.app and launcher/Stop ClassPulse.app; also works from a terminal.
# The old way (.venv/bin/streamlit run classpulse_app.py) keeps working; a service started that way is
# recognised and opened, but never stopped by this launcher.
# Exit codes: 0 ok, 1 failure (the last line of output is a short message for the user).

set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
APP="$ROOT/classpulse_app.py"
PY="$ROOT/.venv/bin/python"
RUN="$ROOT/launcher/run"
LOGS="$ROOT/launcher/logs"
PIDFILE="$RUN/classpulse.pid"
PORTFILE="$RUN/classpulse.port"
SERVER_LOG="$LOGS/classpulse_server.log"
LAUNCHER_LOG="$LOGS/launcher.log"
PORTS="8501 8502 8503 8504 8505 8506 8507 8508 8509 8510"
WAIT_SECONDS=60
export PATH="/usr/bin:/bin:/usr/sbin:/sbin:$PATH"

mkdir -p "$RUN" "$LOGS"

log() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$LAUNCHER_LOG"; }
fail() { log "FAILED: $*"; echo "$*" >&2; exit 1; }

# PID of the process listening on a TCP port on this machine (empty if none).
listener_pid() { lsof -nP -iTCP:"$1" -sTCP:LISTEN -t 2>/dev/null | head -n 1; }

# True if PID is a ClassPulse Streamlit server of THIS project (checked by command line and working directory).
is_classpulse_pid() {
  local pid="$1" cmd cwd
  [ -n "$pid" ] || return 1
  cmd="$(ps -p "$pid" -o command= 2>/dev/null)" || return 1
  case "$cmd" in *streamlit*classpulse_app.py*) ;; *) return 1 ;; esac
  case "$cmd" in *"$APP"*) return 0 ;; esac
  # Started with a relative path (terminal method): require the working directory to be this project.
  cwd="$(lsof -a -p "$pid" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p' | head -n 1)"
  [ "$cwd" = "$ROOT" ]
}

healthy() { curl -fsS --max-time 2 "http://localhost:$1/_stcore/health" 2>/dev/null | grep -q ok; }

# The service this launcher manages, if it is still running: prints "PID PORT".
managed_service() {
  [ -f "$PIDFILE" ] && [ -f "$PORTFILE" ] || return 1
  local pid port
  pid="$(cat "$PIDFILE")"; port="$(cat "$PORTFILE")"
  if is_classpulse_pid "$pid" && [ "$(listener_pid "$port")" = "$pid" ]; then
    echo "$pid $port"; return 0
  fi
  log "removing stale run files (pid $pid, port $port no longer a ClassPulse service)"
  rm -f "$PIDFILE" "$PORTFILE"
  return 1
}

# Any ClassPulse service of this project on the known ports (also one started from a terminal): "PID PORT".
any_classpulse_service() {
  local port pid
  for port in $PORTS; do
    pid="$(listener_pid "$port")"
    if [ -n "$pid" ] && is_classpulse_pid "$pid"; then echo "$pid $port"; return 0; fi
  done
  return 1
}

# CLASSPULSE_NO_BROWSER=1 skips opening the browser (used only by automated checks).
open_browser() {
  if [ "${CLASSPULSE_NO_BROWSER:-}" = "1" ]; then log "browser not opened (CLASSPULSE_NO_BROWSER=1)"; return; fi
  log "opening http://localhost:$1"; open "http://localhost:$1"
}

cmd_open() {
  local found pid port
  if found="$(managed_service)" || found="$(any_classpulse_service)"; then
    read -r pid port <<< "$found"
    if healthy "$port"; then
      log "already running (pid $pid, port $port)"
      open_browser "$port"; echo "ClassPulse is already running: http://localhost:$port"; return 0
    fi
  fi

  [ -x "$PY" ] || fail "The Python environment is missing ($PY). See README.md (Run). Log: $LAUNCHER_LOG"
  [ -f "$APP" ] || fail "classpulse_app.py was not found in $ROOT. Log: $LAUNCHER_LOG"

  port=""
  for p in $PORTS; do
    pid="$(listener_pid "$p")"
    if [ -z "$pid" ]; then port="$p"; break; fi
    log "port $p is used by another program (pid $pid: $(ps -p "$pid" -o command= 2>/dev/null | cut -c1-120)); not touching it"
  done
  [ -n "$port" ] || fail "Ports 8501-8510 are all used by other programs. Close one and try again. Log: $LAUNCHER_LOG"

  log "starting ClassPulse on port $port"
  echo "=== $(date '+%Y-%m-%d %H:%M:%S') start on port $port ===" >> "$SERVER_LOG"
  cd "$ROOT" || fail "Cannot open $ROOT"
  # fileWatcherType none: no auto-reload needed in class, and it stops Streamlit from scanning transformers'
  # lazy modules (which floods the log with harmless torchvision import errors).
  nohup "$PY" -m streamlit run "$APP" --server.port "$port" --server.headless true --server.fileWatcherType none \
    >> "$SERVER_LOG" 2>&1 < /dev/null &
  pid=$!
  echo "$pid" > "$PIDFILE"; echo "$port" > "$PORTFILE"

  for _ in $(seq 1 "$WAIT_SECONDS"); do
    if ! kill -0 "$pid" 2>/dev/null; then
      rm -f "$PIDFILE" "$PORTFILE"
      fail "ClassPulse stopped while starting. Server log: $SERVER_LOG"
    fi
    if healthy "$port" && [ "$(listener_pid "$port")" = "$pid" ]; then
      log "ready (pid $pid, port $port)"
      open_browser "$port"; echo "ClassPulse started: http://localhost:$port"; return 0
    fi
    sleep 1
  done
  fail "ClassPulse did not become ready within $WAIT_SECONDS seconds (it may still be starting). Server log: $SERVER_LOG"
}

cmd_stop() {
  local found pid port
  if found="$(managed_service)"; then
    read -r pid port <<< "$found"
    log "stopping pid $pid (port $port)"
    kill "$pid" 2>/dev/null
    for _ in $(seq 1 15); do kill -0 "$pid" 2>/dev/null || break; sleep 1; done
    if kill -0 "$pid" 2>/dev/null; then
      fail "ClassPulse (pid $pid) did not stop within 15 seconds. Log: $LAUNCHER_LOG"
    fi
    rm -f "$PIDFILE" "$PORTFILE"
    log "stopped"
    echo "ClassPulse stopped. All reflections, imports and review records are kept."; return 0
  fi
  if found="$(any_classpulse_service)"; then
    read -r pid port <<< "$found"
    log "stop requested; ClassPulse on port $port (pid $pid) was not started by the launcher; left running"
    echo "ClassPulse on port $port was started from a terminal, not by this launcher. Stop it there with Ctrl+C. Nothing was stopped."
    return 0
  fi
  echo "ClassPulse is not running."
}

cmd_status() {
  local found pid port
  if found="$(managed_service)"; then read -r pid port <<< "$found"; echo "running (started by launcher): pid $pid, http://localhost:$port"
  elif found="$(any_classpulse_service)"; then read -r pid port <<< "$found"; echo "running (started from a terminal): pid $pid, http://localhost:$port"
  else echo "not running"; fi
}

case "${1:-open}" in
  open) cmd_open ;;
  stop) cmd_stop ;;
  status) cmd_status ;;
  *) echo "usage: $0 open|stop|status"; exit 2 ;;
esac
