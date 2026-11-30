#!/bin/bash
# Load ClickBench's hits into one system, wait until it settles, keep it.
# The system's DDL (sql/SYSTEM-ddl.sql) makes the table. The adapter's
# CB_FORMAT says what its importer reads. tsv is hits.tsv in one insert,
# csv the RFC 4180 CSV parts tsv2csv.c makes, six importers at once. The
# row count must match the file, then the adapter's sys_settle. A snapshot
# already kept is used as it is.
#   load.sh ROWS     0 for the full table
set -euo pipefail
source "$(dirname "$0")/../../lib/common.sh"
ROWS=$1 DS=cb$([ "$1" = 0 ] || echo "$1")
need sys_create_db sys_exec_file sys_import sys_count sys_settle
"$LIB/snap.sh" has "$DS" && { log "$SYSTEM $DS: snapshot kept"; exit 0; }
D=$WORK/hits$([ "$ROWS" = 0 ] || echo "-$ROWS")
[ -f "$D/checked" ] || die "no checked hits.tsv in $D; the get unit makes it"
DDL=$(bench_file "sql/$SYSTEM-ddl.sql")
if [ "$CB_FORMAT" = csv ] && [ ! -f "$D/csv/done" ]; then
  gcc -O2 -o "$WORK/tsv2csv" "$BENCH_ROOT/benchmarks/clickbench/tsv2csv.c"
  rm -rf "$D/csv"; mkdir -p "$D/csv"
  on_clients "$WORK/tsv2csv" 6 "$D/csv/part." < "$D/hits.tsv"; touch "$D/csv/done"
fi
guard
rm -rf "$(ddir "$SYSTEM" "$SYSTEM_VERSION" "$DS")"
OUT=$RUN_DIR/load/$SYSTEM-$DS; mkdir -p "$OUT"
"$LIB/srv.sh" start "$DS"
t0=$(ts)
{
  sys_create_db "$DB"; sys_exec_file "$DB" "$DDL"
  case "$CB_FORMAT" in
  tsv) on_clients "$LIB/import.sh" "$DB" "$CB_TABLE" tsv 0 "$D/hits.tsv";;
  csv) J=(); for f in "$D"/csv/part.*; do on_clients "$LIB/import.sh" "$DB" "$CB_TABLE" , 10000 "$f" & J+=($!); done; waitall "${J[@]}";;
  *) echo "CB_FORMAT of $SYSTEM is $CB_FORMAT, not tsv or csv" >&2; exit 1;;
  esac
  n=$(sys_count "$DB" "$CB_TABLE"); want=$(wc -l < "$D/hits.tsv")
  [ "$n" = "$want" ] || { echo "hits has $n rows, the file $want" >&2; exit 1; }
  echo "LOAD hits rows=$n"
  sys_settle "$DB" "$OUT/settled.txt" olap; cat "$OUT/settled.txt"
  echo "LOADED AND SETTLED in $(echo "$(ts) - $t0" | bc) s"
} 2>&1 | tee "$OUT/load.log"
"$LIB/srv.sh" stop
sync; du -sh "$(ddir "$SYSTEM" "$SYSTEM_VERSION" "$DS")" | tee "$OUT/size.txt"
"$LIB/snap.sh" save "$DS"
