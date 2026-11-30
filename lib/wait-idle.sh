#!/bin/bash
# Wait until a server is idle, its CPU under 3% in six 10 s samples in a row.
# Turborel's maintenance works in the background after a load. Fails if the
# server is not idle within WAIT_IDLE_MAX seconds (default 7200).
# A server that is gone fails it too.
#   wait-idle.sh PID
set -euo pipefail
max=${WAIT_IDLE_MAX:-7200} q=0 t0=$(date +%s)
while [ "$q" -lt 6 ]; do
  [ -d "/proc/$1" ] || { echo "wait-idle.sh: server gone, pid $1 is not running" >&2; exit 1; }
  [ $(( $(date +%s) - t0 )) -lt "$max" ] || { echo "wait-idle.sh: $1 not idle after $max s" >&2; exit 1; }
  c=$(LC_ALL=C pidstat -u -p "$1" 10 1 | awk '/Average/{print int($8)}' || true)
  [ -z "$c" ] && continue
  if [ "$c" -lt 3 ]; then q=$((q + 1)); else q=0; fi
done
