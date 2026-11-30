#!/bin/bash
# Wait until a server is idle: its CPU under 3% in six 10 s samples in a row.
# Turborel's maintenance works in the background after a load. Fails if the
# server is not idle within WAIT_IDLE_MAX seconds (default 7200).
#   wait-idle.sh PID
max=${WAIT_IDLE_MAX:-7200} q=0 t0=$(date +%s)
while [ "$q" -lt 6 ]; do
  [ -d "/proc/$1" ] || exit 0
  [ $(( $(date +%s) - t0 )) -lt "$max" ] || { echo "wait-idle.sh: $1 not idle after $max s" >&2; exit 1; }
  c=$(LC_ALL=C pidstat -u -p "$1" 10 1 | awk '/Average/{print int($8)}')
  [ -z "$c" ] && continue
  [ "$c" -lt 3 ] && q=$((q + 1)) || q=0
done
