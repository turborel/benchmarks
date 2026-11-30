#!/bin/bash
# The side client that samples new orders, as "EPOCH SUM" lines, SUM being
# the sum of D_NEXT_O_ID over all districts. Each new order adds one, so
# six times the change over 10 s is the NOPM of those 10 s, by the same
# count HammerDB takes at the start and the end of its timed window. It
# samples every second until the sum first grows, which is when the
# virtual users, logged in, place their first orders, and every 10 s from
# that sample on. The first sample that grew anchors the ramp-up and the
# timed window (benchmarks/tpcc/hammerdb/unit.sh, plot/extract.py).
#   nopm.sh      (runs until killed)
# No -e, so a failed sample is logged as "error" and sampling goes on.
set -uo pipefail
source "$(dirname "$0")/../../../lib/common.sh"
q="SELECT SUM(D_NEXT_O_ID) FROM DISTRICT"
step=1 first=''
next=$(date +%s.%N)
while :; do
  t=$(ts)
  v=$(sys_scalar "$DB" "$q")
  if [[ "$v" =~ ^[0-9]+$ ]]; then
    echo "$t $v"
    if [ -z "$first" ]; then first=$v
    elif [ "$step" = 1 ] && [ "$v" -gt "$first" ]; then step=10 next=$t
    fi
  else
    echo "$t error"
  fi
  next=$(echo "$next + $step" | bc); sleep "$(echo "$next - $(date +%s.%N)" | bc | awk '{print ($1 > 0) ? $1 : 0}')"
done
