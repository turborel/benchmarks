#!/bin/bash
# Check the machine is quiet before a measured step. No compiler, no
# database server, no monitor or client of the suite left from a killed
# step. Exits 1 if not. Prints load, free memory and free disk.
#   clean.sh
set -euo pipefail
source "$(dirname "$0")/common.sh"
bad=0
busy=$(pgrep -cx 'rustc|cargo|cc1|cc1plus|ld|ld\.lld|mold|clang|make' || true)
[ "$busy" -gt 0 ] && { echo "unclean: $busy compiler processes"; bad=1; }
# A monitor left over from a killed step skews every number after it.
mons=$(pgrep -cx 'vmstat|pidstat|mpstat|iostat' || true)
[ "$mons" -gt 0 ] && { echo "unclean: $mons monitor processes left running"; bad=1; }
# Every adapter's server process name, and the usual database servers.
procs="mysqld mariadbd sysbench"
for m in "$BENCH_ROOT"/systems/*/adapter.sh; do
  procs="$procs $(sed -n 's/^PROCNAMES="\(.*\)"$/\1/p' "$m")"
done
for c in $procs; do
  # The kernel keeps 15 characters of a process name.
  n=$(pgrep -cx "${c:0:15}" || true)
  [ "$n" -gt 0 ] && { echo "unclean: $n $c processes"; bad=1; }
done
# Clients and helpers of the suite left from a step that was killed.
for p in hammerdbcli '(^|/)tclsh[0-9.]*( |$)' 'qsession\.(tcl|py)' 'hdbsql\.py' '/lib/spread\.py' '/nopm\.sh' '/lib/ckpt\.sh pace'; do
  n=$(pgrep -f "$p" | grep -cvx "$$" || true)
  [ "$n" -gt 0 ] && { echo "unclean: $n processes matching $p"; bad=1; }
done
echo "load $(cut -d' ' -f1 /proc/loadavg); mem avail $(free -g | awk '/Mem:/{print $7}') GB; free on $WORK $(df -BG --output=avail "$WORK" | tail -1 | xargs)"
exit $bad
