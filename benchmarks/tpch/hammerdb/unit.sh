#!/bin/bash
# One measured TPC-H run through HammerDB's TPROC-H driver. Restore the
# schema, start the server, read its files once, then a warm-up query set
# and one timed set, each one HammerDB run of one virtual user under the
# monitors. Each run is its own unit with its own server start and warm-up.
#
# The driver draws each set's parameters from a seed the unit gives
# (HAMMERDB_SET_SEED, set N of a HammerDB run seeds with it plus N), so
# every system runs the same parameters in the same set. A run's warm-up
# seeds from SEED_BASE + 100 * RUN + 50 and its timed set from SEED_BASE +
# 100 * RUN, so the warm-up does not run the timed set's texts and each run
# draws its own. After its clock stops the driver writes the set's texts
# to HAMMERDB_QUERY_LOG, and the unit keeps each query's parameters, read
# by matching the driver's templates, in params.json beside the set's
# manifest. A set without its log fails the unit, and so does a query
# error (raise_query_error) or fewer than 22 completed queries. After each
# timed set its logged texts run again untimed, one file each, their rows
# to SET/rows for plot/compare.py, so every timed set's answers are checked.
#   unit.sh SF RUN SEED_BASE
set -euo pipefail
source "$(dirname "$0")/../../../lib/common.sh"
SF=$1 RUNN=$2 SEED_BASE=$3 DS=hdbh$1
need hdb_driver
export MON_CAP=$(( 22 * 3600 ))
DRIVER=${HAMMERDB_SRC:-$HAMMERDB}/$(hdb_driver)
[ -f "$DRIVER" ] || die "no driver $DRIVER (HAMMERDB_SRC)"
guard
OUT=$RAW/$SYSTEM/sf$SF/run$RUNN
rm -rf "$OUT"; mkdir -p "$OUT"
"$LIB/clean.sh" > "$OUT/clean.txt" || { cat "$OUT/clean.txt"; exit 1; }
"$LIB/snap.sh" restore "$DS"
"$LIB/srv.sh" start "$DS"
prewarm "$DS" "$(ddir "$SYSTEM" "$SYSTEM_VERSION" "$DS")"
cd "$HAMMERDB"
for s in warmup set1; do
  d=$OUT/$s; mkdir -p "$d/queries"
  off=0; [ "$s" = warmup ] && off=50
  seed=$(( SEED_BASE + 100 * RUNN + off ))
  "$LIB/hdb-tcl.sh" tpch run "$SF" 1 > "$d/run.tcl"
  # hammerdbcli auto exits 1 even after a good run, so success is its output.
  HAMMERDB_SET_SEED=$seed HAMMERDB_QUERY_LOG=$d/queries TMP=$d mon "$d" -- ./hammerdbcli auto "$d/run.tcl" || true
  rm -f "$d"/*.db "$d"/*.DB  # HammerDB copies its own databases into TMP
  n=$(grep -c "query [0-9]* completed in" "$d/client.log" || true)
  if [ "$n" -lt 22 ] || grep -qiE "Query Failed|Error in Virtual User|^Vuser [0-9]+:.*error" "$d/client.log"; then
    echo "$SYSTEM sf$SF run$RUNN $s: $n of 22 queries completed, or an error; see $d/client.log" >&2; exit 1
  fi
  logf=$(find "$d/queries" -maxdepth 1 -name 'set*-vu*.sql' 2>/dev/null | sort | head -1)
  [ -n "$logf" ] || die "$s wrote no query log to $d/queries; the HammerDB fork's driver must read HAMMERDB_QUERY_LOG"
  grep -q "^-- seed $(( seed + 1 ))\$" "$logf" || die "$s logged no texts for seed $(( seed + 1 )) in $logf"
  python3 -I "$BENCH_ROOT/benchmarks/tpch/hammerdb/hdbsql.py" params "$DRIVER" "$logf" "$d/params.json"
  { echo "hammerdb_set_seed: $seed"; echo "seed: $(( seed + 1 ))"
    echo "query_log: ${logf#"$OUT/"}"; echo "data_sha256: $(cut -d' ' -f2 "$WORK/tpch/sf$SF/SHA256" 2>/dev/null || echo unknown)"; } >> "$d/manifest.txt"
  grep -E "Completed 1 query set" "$d/client.log" | sed "s/^/$SYSTEM sf$SF run$RUNN $s /"
  if [ "$s" != warmup ]; then
    python3 -I "$BENCH_ROOT/benchmarks/tpch/hammerdb/hdbsql.py" split "$logf" "$d/queries"
    rows_pass "$d/queries" "$d/untimed" 3600
    mv "$d/untimed/rows" "$d/rows"; mv "$d/untimed/client.log" "$d/rows.log"; rmdir "$d/untimed"
  fi
done
"$LIB/srv.sh" stop
