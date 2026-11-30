#!/bin/bash
# The side client that samples new orders. Every 10 s the sum of
# D_NEXT_O_ID over all districts, as "EPOCH SUM" lines. Each new order adds
# one, so six times the change over 10 s is the NOPM of those 10 s, by the
# same count HammerDB takes at the start and the end of its timed window.
#   nopm.sh      (runs until killed)
set -uo pipefail
source "$(dirname "$0")/../../../lib/common.sh"
q="SELECT SUM(D_NEXT_O_ID) FROM DISTRICT"
next=$(date +%s)
while :; do
  t=$(ts)
  v=$(sys_scalar "$DB" "$q")
  [[ "$v" =~ ^[0-9]+$ ]] && echo "$t $v" || echo "$t error"
  next=$(( next + 10 )); sleep "$(echo "$next - $(date +%s.%N)" | bc | awk '{print ($1 > 0) ? $1 : 0}')"
done
