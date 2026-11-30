#!/bin/bash
# Load TPC-H scale factor SF for the hammerdb driver into one system, settle
# it, keep it. Every system gets the same rows, the TPC's dbgen files that
# benchmarks/tpch's gen.sh made once, so the check pass can compare their
# results. HammerDB's own build is not used, as it draws its rows with Tcl's
# unseeded random numbers, other rows on each build.
#
# The steps are those of HammerDB's build, with its statements, kept in the
# system's own files (systems/SYSTEM/bench/tpch/hammerdb). Its user and schema
# are made by the adapter's hdb_prepare, then its tables (schema.sql), the
# rows of each table in the column order its CREATE TABLE gives, a row
# count that must match the files, its keys and indexes (indexes.sql), its
# statistics step (stats.sql, where the driver has one), and the adapter's
# sys_settle. The data's checksum goes beside the load. A snapshot already
# kept is used as it is.
#   load.sh SF
set -euo pipefail
source "$(dirname "$0")/../../../lib/common.sh"
SF=$1 DS=hdbh$1 TBL=$WORK/tpch/sf$1
need hdb_prepare sys_exec_file sys_import sys_count sys_settle
"$LIB/snap.sh" has "$DS" && { log "$SYSTEM $DS: snapshot kept"; exit 0; }
[ -f "$TBL/done" ] || die "no generated data in $TBL; the gen unit makes it"
SCHEMA=$(bench_file hammerdb/schema.sql) INDEXES=$(bench_file hammerdb/indexes.sql)
STATS=$(bench_file hammerdb/stats.sql 2>/dev/null || true)
guard
rm -rf "$(ddir "$SYSTEM" "$SYSTEM_VERSION" "$DS")"
OUT=$RUN_DIR/load/$SYSTEM-$DS; mkdir -p "$OUT"
cp "$TBL/SHA256" "$OUT/data.sha256"
"$LIB/srv.sh" start "$DS"
t0=$(ts)
{
  hdb_prepare; sys_exec_file "$DB" "$SCHEMA"
  for t in region nation supplier customer part partsupp orders lineitem; do t1=$(ts); J=()
    F=$(python3 -I "$BENCH_ROOT/benchmarks/tpch/hammerdb/hdbsql.py" columns "$SCHEMA" "$t")
    for f in "$TBL/$t".tbl*; do
      sed 's/|$//' "$f" | awk -F'|' -v OFS='|' "{print $F}" | on_clients "$LIB/import.sh" "$DB" "$t" '|' 100000 & J+=($!)
    done; waitall "${J[@]}"
    n=$(sys_count "$DB" "$t"); want=$(cat "$TBL/$t".tbl* | wc -l)
    [ "$n" = "$want" ] || { echo "$t has $n rows, the files $want" >&2; exit 1; }
    echo "LOAD $t $(echo "$(ts) - $t1" | bc) s rows=$n"
  done
  t1=$(ts); sys_exec_file "$DB" "$INDEXES"; echo "INDEXES $(echo "$(ts) - $t1" | bc) s"
  if [ -n "$STATS" ]; then t1=$(ts); sys_exec_file "$DB" "$STATS"; echo "STATISTICS $(echo "$(ts) - $t1" | bc) s"; fi
  sys_settle "$DB" "$OUT/settled.txt" olap; cat "$OUT/settled.txt"
  echo "LOADED AND SETTLED in $(echo "$(ts) - $t0" | bc) s"
} 2>&1 | tee "$OUT/load.log"
"$LIB/srv.sh" stop
sync; du -sh "$(ddir "$SYSTEM" "$SYSTEM_VERSION" "$DS")" | tee "$OUT/size.txt"
"$LIB/snap.sh" save "$DS"
