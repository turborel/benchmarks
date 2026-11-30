#!/bin/bash
# Print the HammerDB CLI script for one step. Every option set is in it.
# The adapter's hdb_conn gives the driver and connection lines, HDB_PREFIX
# its option prefix, and hdb_extra the options of its own for a step.
#   hdb-tcl.sh tpcc build W
#   hdb-tcl.sh tpcc run W VUS RAMPUP_MIN DURATION_MIN ALLWAREHOUSE
#   hdb-tcl.sh tpch run SF QUERYSETS
set -euo pipefail
source "$(dirname "$0")/common.sh"
BM=$1 ACT=$2; shift 2
need hdb_conn hdb_extra
P=$HDB_PREFIX
hdb_conn
[ "$BM" = tpcc ] && echo "dbset bm TPC-C" || echo "dbset bm TPC-H"
case "$BM-$ACT" in
tpcc-build) W=$1
  echo "diset tpcc ${P}_count_ware $W"; echo "diset tpcc ${P}_num_vu $(( W < 16 ? W : 16 ))"
  hdb_extra build
  echo buildschema;;
tpcc-run) W=$1 V=$2 R=$3 M=$4 ALL=$5
  echo "diset tpcc ${P}_count_ware $W"
  hdb_extra run
  echo "diset tpcc ${P}_driver timed"; echo "diset tpcc ${P}_rampup $R"; echo "diset tpcc ${P}_duration $M"
  echo "diset tpcc ${P}_allwarehouse $ALL"; echo "diset tpcc ${P}_timeprofile true"
  # Each virtual user's transaction limit, set alike for every system, so
  # the timed duration ends the run, not the count.
  echo "diset tpcc ${P}_total_iterations 2147483647"
  # The time profile (timeprofile true) keeps a uniform sample of each
  # virtual user's call times per transaction, its reservoir, and its job
  # storage, both left at HammerDB's defaults (config/generic.xml, 10^4
  # times and on). Its summary feeds every kept time through the reservoir
  # again in Tcl as the run ends, so a larger reservoir outlasts the run's
  # quit and leaves the summary unwritten.
  echo loadscript; echo "vuset vu $V"; echo "vuset logtotemp 1"; echo "vuset unique 0"
  echo "tcset refreshrate 10"; echo "tcset logtotemp 1"; echo "tcset unique 0"; echo "tcset timestamps 1"
  echo tcstart; echo vurun; echo tcstop;;
tpch-run) SF=$1 QS=$2
  echo "diset tpch ${P}_scale_fact $SF"; echo "diset tpch ${P}_total_querysets $QS"
  # A query error ends the run instead of being printed and timed. Verbose
  # stays off. It would log each query's text and parameters, but HammerDB
  # prints every result row inside its timer with it, so the time would be
  # mostly printing. Each set's parameters are logged outside the timed
  # region instead (HAMMERDB_QUERY_LOG, benchmarks/tpch/hammerdb/unit.sh).
  echo "diset tpch ${P}_raise_query_error true"; echo "diset tpch ${P}_verbose false"
  hdb_extra run
  echo loadscript; echo "vuset vu 1"; echo "vuset logtotemp 1"; echo "vuset unique 0"; echo vurun;;
*) sed -n 2,8p "$0"; exit 2;;
esac
# quit ends the CLI. HammerDB 6.1 raises a Tcl error from it after the work
# is done, so the scripts judge a step by its own output, not the exit code.
echo quit
