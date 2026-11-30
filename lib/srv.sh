#!/bin/bash
# Start and stop the unit's server, pinned to SERVER_CPUS, through the
# adapter of SYSTEM.
#   srv.sh start DS      the data is work/data/SYSTEM-VERSION-DS
#   srv.sh stop          stops whichever server of the suite runs
#   srv.sh status
# start writes work/run/SYSTEM.state, which mon.sh reads. A server that
# does not answer its health query after the start, or runs another
# version than the plan's, fails the step.
set -euo pipefail
source "$(dirname "$0")/common.sh"
spread() {
  [ "$SPREAD" = 1 ] || return 0
  nohup python3 "$LIB/spread.py" "$1" --cpus "$SERVER_CPUS" --log "$WORK/logs/spread-$SYSTEM.log" >/dev/null 2>&1 </dev/null &
  echo $! > "$RUN/$SYSTEM.spread"
}
case "${1:-}" in
start)
  DS=${2:?dataset}
  D=$(ddir "$SYSTEM" "$SYSTEM_VERSION" "$DS")
  [ -f "$RUN/$SYSTEM.state" ] && { echo "$SYSTEM already running" >&2; exit 1; }
  sys_start "$D"
  # shellcheck source=/dev/null # the server's state, as sys_start wrote it
  source "$RUN/$SYSTEM.state"
  spread "$PID"
  sys_health || { echo "$SYSTEM started but does not answer" >&2; exit 1; }
  # The versions as the running server gives them. A version other than
  # the plan's fails the step. The run keeps them in RUN_DIR/versions.
  sys_versions > "$RUN/$SYSTEM.versions"
  v=$(sed -n 's/^version: //p' "$RUN/$SYSTEM.versions")
  [ "${v%% *}" = "$SYSTEM_VERSION" ] || { echo "$SYSTEM runs version '$v', the plan wants $SYSTEM_VERSION" >&2; exit 1; }
  if [ -n "${RUN_DIR:-}" ]; then mkdir -p "$RUN_DIR/versions"; cp "$RUN/$SYSTEM.versions" "$RUN_DIR/versions/$SYSTEM.txt"; fi
  log "$SYSTEM started, data $D";;
stop)
  for f in "$RUN"/*.state; do
    [ -f "$f" ] || continue
    s=$(basename "$f" .state)
    [ -f "$RUN/$s.spread" ] && { kill "$(cat "$RUN/$s.spread")" 2>/dev/null || true; rm -f "$RUN/$s.spread"; }
    # The server that runs may be another system's, left by a killed step.
    # shellcheck source=/dev/null # that system's adapter and state
    ( SYSTEM=$s; source "$BENCH_ROOT/systems/$s/adapter.sh"; source "$f"; sys_stop )
    rm -f "$f"; log "$s stopped"
  done;;
status) for f in "$RUN"/*.state; do [ -f "$f" ] && cat "$f"; done; true;;
*) sed -n 2,8p "$0"; exit 2;;
esac
